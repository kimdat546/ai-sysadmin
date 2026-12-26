"""Offline resource matching: where should a RAM/time-bound job run?

Rule based, simulation only. Nothing here executes a job, contacts a network,
or grants permission. Unknown is never converted to zero.
"""
import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.contracts import TELEMETRY_TTL, telemetry_freshness
from app.json_input import strict_json
from app.registry import Slug, UtcTimestamp, create_private, now_utc, MAX_BYTES

BYTES_PER_MIB = 2**20
RAM_UNIT_NOTE = "--ram-gb nhận GiB (1 GiB = 1024 MiB)"
DEFAULT_MAX_AGE = timedelta(hours=24)  # same freshness rule as registry (>24h = stale)
HEADROOM_PERCENT = 20  # proposed safety margin, overridable per job
MIN_HEADROOM_MIB = 256
Count = Annotated[int, Field(ge=0, le=2**31 - 1)]
Amount = Annotated[int, Field(ge=0, le=2**63 - 1)]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class CostModel(Strict):
    """Marginal cost of one job on this machine, integer microunits of `currency`."""
    basis: Literal["fixed_sunk", "metered", "unknown"]
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")] | None = None
    rate_microunits_per_hour: Amount | None = None
    fixed_monthly_microunits: Amount | None = None  # informational; paid regardless of this job

    @model_validator(mode="after")
    def coherent(self):
        if self.basis == "metered" and (self.rate_microunits_per_hour is None or self.currency is None):
            raise ValueError("metered cost needs rate and currency")
        if self.basis != "metered" and self.rate_microunits_per_hour is not None:
            raise ValueError("only metered costs may specify an hourly rate")
        if self.fixed_monthly_microunits is not None and self.currency is None:
            raise ValueError("monthly amount needs currency")
        return self


class Machine(Strict):
    id: Slug
    source: Literal["fixture", "sanitized-export"]
    source_ref: Slug
    observed_at: datetime
    status: Literal["online", "offline", "unknown"]
    ram_available_mib: Count | None
    window_minutes: Count | None  # how long the host may be used; None = unknown
    access: Literal["allow", "deny", "unknown"]  # observed permission, not a grant
    cost: CostModel

    @field_validator("observed_at")
    @classmethod
    def utc_only(cls, value):
        if value.utcoffset() != timedelta(0):
            raise ValueError("UTC timestamp required")
        return value.astimezone(timezone.utc)


class MachineSet(Strict):
    machines: list[Machine] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique(self):
        if len({m.id for m in self.machines}) != len(self.machines):
            raise ValueError("duplicate machine id")
        return self


class Job(Strict):
    ram_mib: Annotated[int, Field(gt=0, le=2**31 - 1)]
    minutes: Annotated[int, Field(gt=0, le=10080)]
    headroom_percent: Annotated[int, Field(ge=0, le=100)] = HEADROOM_PERCENT
    max_cost_microunits: Amount = 0  # budget; default is USD 0 incremental
    max_cost_currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")] = "USD"
    max_age_seconds: Annotated[int, Field(gt=0, le=timedelta.max.days * 86400)] = int(DEFAULT_MAX_AGE.total_seconds())

    @property
    def required_mib(self):
        return self.ram_mib + max(MIN_HEADROOM_MIB, -(-self.ram_mib * self.headroom_percent // 100))


def load_machines(path: Path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("machine file too large")
    return MachineSet.model_validate_json(strict_json(raw, max_bytes=MAX_BYTES)).machines


def _estimate(machine: Machine, job: Job):
    """Return (microunits|None, currency|None, note)."""
    cost = machine.cost
    if cost.basis == "fixed_sunk":
        if cost.currency is None:
            return None, None, "chưa rõ đơn vị tiền của chi phí cố định"
        return 0, cost.currency, "theo giả định phí cố định, phát sinh thêm 0 (không tính điện)"
    if cost.basis == "metered":
        micro = -(-cost.rate_microunits_per_hour * job.minutes // 60)  # round up
        return micro, cost.currency, "tính theo giờ, làm tròn lên"
    return None, cost.currency, "chưa rõ chi phí"


def evaluate(machine: Machine, job: Job, now: datetime, *, telemetry=False):
    reasons = []
    age = now - machine.observed_at
    if age < timedelta(0):
        reasons.append("future_observation")
        freshness = "unknown"
    elif age > timedelta(seconds=job.max_age_seconds) or (telemetry and telemetry_freshness(age) == "stale"):
        reasons.append("stale")
        freshness = "stale"
    else:
        freshness = "fresh"
    if telemetry and freshness != "fresh":
        # Keep the original sample in placement.evidence only. Its permission,
        # price and capacity cannot describe the machine at the decision time.
        machine = machine.model_copy(update=dict(
            access="unknown", status="unknown", ram_available_mib=None,
            window_minutes=None, cost=CostModel(basis="unknown")))
    if machine.access != "allow":
        reasons.append("permission_denied" if machine.access == "deny" else "permission_unknown")
    status = machine.status
    if status != "online":
        reasons.append("status_" + status)
    if machine.ram_available_mib is None:
        reasons.append("ram_unknown")
    elif machine.ram_available_mib < job.required_mib:
        reasons.append("ram_insufficient")
    if machine.window_minutes is None:
        reasons.append("window_unknown")
    elif machine.window_minutes < job.minutes:
        reasons.append("window_too_short")
    micro, currency, note = _estimate(machine, job)
    if micro is None:
        reasons.append("cost_unknown")
    elif currency != job.max_cost_currency:
        reasons.append("currency_mismatch")
    elif micro > job.max_cost_microunits:
        reasons.append("over_budget")
    spare = None if machine.ram_available_mib is None else machine.ram_available_mib - job.required_mib
    return {
        "id": machine.id, "eligible": not reasons, "reasons": reasons,
        "source": machine.source, "source_ref": machine.source_ref,
        "observed_at": machine.observed_at.isoformat(), "age_seconds": age.total_seconds(),
        "freshness": freshness, "status": status, "access": machine.access,
        "ram_available_mib": machine.ram_available_mib, "ram_spare_mib": spare,
        "window_minutes": machine.window_minutes,
        "cost": {"estimate_microunits": micro, "currency": currency, "basis": machine.cost.basis,
                 "rate_microunits_per_hour": machine.cost.rate_microunits_per_hour,
                 "note": note, "electricity_microunits": None, "fixed_monthly_microunits": machine.cost.fixed_monthly_microunits},
    }


def job_summary(job: Job):
    return {"min_headroom_mib": MIN_HEADROOM_MIB, "headroom_mib": job.required_mib - job.ram_mib,
            "ram_mib": job.ram_mib, "minutes": job.minutes, "headroom_percent": job.headroom_percent,
            "required_mib_with_headroom": job.required_mib, "unit_note": "RAM tính bằng MiB",
            "max_cost_microunits": job.max_cost_microunits, "max_cost_currency": job.max_cost_currency,
            "max_age_seconds": job.max_age_seconds}


def recommend(machines, job: Job, now: datetime, *, telemetry=False):
    if now.utcoffset() != timedelta(0):
        raise ValueError("UTC now required")
    rows = [evaluate(m, job, now, telemetry=telemetry) for m in machines]
    eligible = sorted((r for r in rows if r["eligible"]),
                      key=lambda r: (r["cost"]["estimate_microunits"], -r["ram_spare_mib"], r["id"]))
    return {
        "mode": "simulation", "executed": False, "as_of": now.isoformat(),
        "ranking": [r["id"] for r in eligible],
        "job": job_summary(job),
        "decision": "recommend" if eligible else "no_candidate",
        "selected": eligible[0]["id"] if eligible else None,
        "candidates": rows,
    }


REASON_VI = {
    "stale": "dữ liệu cũ quá hạn", "future_observation": "thời điểm quan sát nằm trong tương lai",
    "permission_denied": "quyền bị từ chối", "permission_unknown": "chưa rõ quyền (mặc định từ chối)",
    "status_offline": "máy offline", "status_unknown": "chưa rõ trạng thái",
    "ram_unknown": "chưa rõ RAM khả dụng", "ram_insufficient": "RAM khả dụng không đủ",
    "window_unknown": "chưa rõ thời gian máy được dùng", "window_too_short": "thời gian dùng máy ngắn hơn yêu cầu",
    "cost_unknown": "chưa rõ chi phí (không coi là 0)", "currency_mismatch": "khác đơn vị tiền tệ ngân sách",
    "over_budget": "vượt ngân sách",
}


def _money(micro, currency):
    return "chưa rõ" if micro is None else f"{micro // 1_000_000}.{micro % 1_000_000:06d} {currency} ({micro} microunit)"


def render_vi(result):
    job = result["job"]
    lines = [
        f"[MÔ PHỎNG – không chạy thật] {result['as_of']} · {job['unit_note']}",
        f"Cần {job['ram_mib']} MiB trong {job['minutes']} phút. Dự phòng {job['headroom_percent']}% "
        f"làm tròn lên, tối thiểu {job['min_headroom_mib']} MiB, áp dụng {job['headroom_mib']} MiB. "
        f"Tổng cần {job['required_mib_with_headroom']} MiB.",
        f"Ngân sách phát sinh {_money(job['max_cost_microunits'], job['max_cost_currency'])}. "
        f"Tuổi dữ liệu tối đa {job['max_age_seconds']} giây.",
        "Xếp hạng theo chi phí phát sinh tăng dần, rồi RAM dư giảm dần, rồi ID tăng dần. "
        + (" > ".join(result["ranking"]) or "Không có máy đủ điều kiện."),
    ]
    if result["selected"]:
        lines.append(f"Đề xuất chạy ở: {result['selected']}.")
    else:
        lines.append("Không có máy phù hợp: xếp hàng chờ hoặc bổ sung dữ liệu/quyền. Không tự thực thi.")
    for c in result["candidates"]:
        tag = "CHỌN" if c["id"] == result["selected"] else ("ĐỦ ĐIỀU KIỆN" if c["eligible"] else "LOẠI")
        why = "; ".join(REASON_VI[r] for r in c["reasons"]) or "đủ RAM, dữ liệu mới, có quyền, trong ngân sách"
        cost = c["cost"]
        note = cost["note"]
        if cost["basis"] == "metered":
            rate = _money(cost["rate_microunits_per_hour"], cost["currency"])
            note = f"{rate}/giờ × {job['minutes']} phút / 60, {note}"
        ram = c["ram_available_mib"]
        window = c["window_minutes"]
        spare = c["ram_spare_mib"]
        balance = "chưa rõ" if spare is None else f"{'thiếu' if spare < 0 else 'dư'} {abs(spare)} MiB"
        access = {"allow": "cho phép", "deny": "từ chối", "unknown": "chưa rõ"}[c["access"]]
        freshness = {"fresh": "còn hạn", "stale": "quá hạn", "unknown": "chưa rõ"}[c["freshness"]]
        lines.extend([
            f"- {c['id']} [{tag}] {why}.",
            f"  RAM khả dụng {ram if ram is not None else 'chưa rõ'} MiB ({balance} so với tổng cần), "
            f"thời gian cho phép {window if window is not None else 'chưa rõ'} phút.",
            f"  Quyền ghi nhận {access}, nguồn {c['source']}/{c['source_ref']}, "
            f"quan sát {c['observed_at']} (chênh lệch {c['age_seconds']} giây, {freshness}).",
            f"  Phát sinh {_money(cost['estimate_microunits'], cost['currency'])} – {note}. "
            f"Điện {_money(cost['electricity_microunits'], cost['currency'])}, "
            f"phí tháng {_money(cost['fixed_monthly_microunits'], cost['currency'])} (tính riêng).",
        ])
    lines.append("Gợi ý ngoại tuyến từ dữ liệu giả lập hoặc đã làm sạch. Không cấp quyền hay xác nhận hóa đơn.")
    return "\n".join(lines)


HISTORY_SCHEMA = (
    "CREATE TABLE decisions (id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "as_of TEXT NOT NULL, decision TEXT NOT NULL, selected TEXT, payload TEXT NOT NULL)"
)


def check_history(conn, *, create=False):
    objects = conn.execute("SELECT sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*' LIMIT 2").fetchall()
    if conn.execute("PRAGMA user_version").fetchone()[0] != 0:
        raise ValueError("unexpected database version")
    if create and not objects:
        conn.execute(HISTORY_SCHEMA)
    elif objects != [(HISTORY_SCHEMA,)]:
        raise ValueError("expected dedicated decision history")


def record_decision(db: Path, result):
    """Append only to a dedicated history, never to the resource registry."""
    create_private(db)
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=rwc", uri=True)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        check_history(conn, create=True)
        conn.execute("INSERT INTO decisions (as_of, decision, selected, payload) VALUES (?,?,?,?)",
                     (result["as_of"], result["decision"], result["selected"],
                      json.dumps(result, sort_keys=True, ensure_ascii=False)))


def history_job(raw):
    if not isinstance(raw, dict):
        raise ValueError("invalid job")
    job = Job.model_validate({k: raw[k] for k in Job.model_fields if k in raw})
    expected = job_summary(job)
    if "ram_flag" in raw:
        flag, value = raw["ram_flag"], raw.get("ram_value")
        if (flag not in (None, "--ram-gb", "--ram-gib", "--ram-decimal-gb")
                or type(value) is not int or value <= 0 or (flag is None and value != 4)):
            raise ValueError("invalid RAM input")
        expected.update(ram_details(flag, value))
        if -(-expected["ram_bytes"] // BYTES_PER_MIB) != job.ram_mib:
            raise ValueError("inconsistent RAM")
    elif raw.get("unit_note") == RAM_UNIT_NOTE:
        expected["unit_note"] = RAM_UNIT_NOTE  # pre-decimal CLI
    if json.dumps(expected, sort_keys=True) != json.dumps(raw, sort_keys=True):
        raise ValueError("invalid job summary")
    return expected


class HistoryCandidate(BaseModel):
    """Only fields needed to cross-check the stored summary."""
    id: Slug
    eligible: bool
    reasons: list[str]


class HistoryRanking(BaseModel):
    ranking: list[Slug] = Field(max_length=200)
    candidates: list[HistoryCandidate] = Field(min_length=1, max_length=200)


def check_ranking(data, selected):
    summary = HistoryRanking.model_validate(data, strict=True)
    ranking, candidates = summary.ranking, summary.candidates
    eligible = {c.id for c in candidates if c.eligible}
    if (len({c.id for c in candidates}) != len(candidates)
            or any(c.eligible != (not c.reasons) for c in candidates)
            or len(ranking) != len(eligible) or set(ranking) != eligible
            or (ranking[0] if ranking else None) != selected):
        raise ValueError("inconsistent decision ranking")


CAPACITY_REASON_VI = {
    **REASON_VI,
    "incident": "có cảnh báo",
    "privacy": "mức bảo mật chưa rõ hoặc không phù hợp",
    "cpu": "CPU rảnh chưa rõ hoặc không đủ",
    "disk_reserve": "đĩa trống chưa rõ hoặc không đủ dự phòng",
    "billing_unknown": "thiếu số liệu hóa đơn",
    "billing_stale": "hóa đơn quá hạn",
    "billing_period": "kỳ tính phí không bao trọn tác vụ",
    "billing_mismatch": "loại phí hoặc tiền tệ không khớp giá",
    "billing_ambiguous": "có khoản phí khác chưa xác định được giá biên",
    "quota_unknown": "chưa rõ quota",
    "quota_stale": "quota quá hạn",
    "quota_period": "kỳ quota không bao trọn tác vụ",
    "quota_unit": "quota không tính theo phút",
    "quota_insufficient": "không đủ quota",
    "period_mismatch": "kỳ phí và kỳ quota không khớp",
}


class CapacityCandidate(Strict):
    id: Slug
    observed_at: UtcTimestamp
    eligible: bool
    reasons: list[Annotated[str, Field(pattern=r"^[a-z_]{1,48}$")]] = Field(max_length=40)

    @field_validator("reasons")
    @classmethod
    def known_reasons(cls, value):
        if len(set(value)) != len(value) or set(value) - CAPACITY_REASON_VI.keys():
            raise ValueError("invalid capacity reasons")
        return value


class CapacityReceipt(Strict):
    source: Literal["live", "sanitized-export", "fixture"]
    clock: Literal["system", "replay"]
    cpu: int = Field(gt=0, le=1024)
    disk_mib: int = Field(gt=0, le=2**31 - 1)
    privacy: Literal["public", "private"]
    candidates: list[CapacityCandidate] = Field(min_length=1, max_length=3)


def capacity_summary(data, job, as_of):
    receipt = CapacityReceipt.model_validate({k: data[k] for k in CapacityReceipt.model_fields if k in data})
    for index, candidate in enumerate(receipt.candidates, 1):
        age = as_of - candidate.observed_at
        freshness = telemetry_freshness(age)
        reasons = set(candidate.reasons)
        if (freshness == "unknown" or (freshness == "stale") != ("stale" in reasons)
                or "future_observation" in reasons
                or ("status_offline" in reasons and "status_unknown" in reasons)
                or (freshness == "stale" and not {"status_unknown", "incident"} <= reasons)):
            raise ValueError("inconsistent sample time or status")
        if receipt.source == "live" and (
                candidate.id != f"node-{index}" or not {"permission_unknown", "cost_unknown",
                                                      "quota_unknown", "billing_unknown"} <= set(candidate.reasons)):
            raise ValueError("inconsistent live evidence")
    if ((receipt.source == "live" and (receipt.clock != "system" or data["selected"] is not None))
            or job["max_cost_microunits"] != 0 or job["max_cost_currency"] != "USD"
            or job["max_age_seconds"] != TELEMETRY_TTL.total_seconds() or job["headroom_percent"] != HEADROOM_PERCENT
            or job.get("ram_flag") not in ("--ram-decimal-gb", "--ram-gib")):
        raise ValueError("invalid capacity receipt")
    return receipt.model_dump(mode="json")


def read_history(db: Path):
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        check_history(conn)
        rows = []
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_BYTES)
        for i, a, d, selected, payload in conn.execute(
                "SELECT id, as_of, decision, selected, payload FROM decisions ORDER BY id"):
            # Only stored estimates can reach 22 digits at the maximum rate and duration.
            data = json.loads(strict_json(payload, max_bytes=MAX_BYTES, integer_digits=22))
            capacity = isinstance(data, dict) and data.get("kind") == "capacity-v1"
            if isinstance(data, dict) and not capacity and ("kind" in data or "clock" in data):
                raise ValueError("unknown history format")
            empty = "queue" if capacity else "no_candidate"
            if (not isinstance(data, dict) or data.get("mode") != "simulation"
                    or data.get("executed") is not False or i <= 0
                    or not isinstance(a, str) or datetime.fromisoformat(a).utcoffset() != timedelta(0)
                    or datetime.fromisoformat(a).isoformat() != a
                    or d not in ("recommend", empty) or (selected is None) != (d == empty)
                    or any(k not in data or data[k] != v for k, v in (("as_of", a), ("decision", d), ("selected", selected)))):
                raise ValueError("invalid decision")
            check_ranking(data, selected)
            job = history_job(data.get("job"))
            row = {"id": i, "as_of": a, "decision": d, "selected": selected, "job": job}
            if capacity:
                row.update(capacity_summary(data, job, datetime.fromisoformat(a)))
            rows.append(row)
        return rows


def ram_input(args):
    if args.ram_decimal_gb is not None:
        flag, value = "--ram-decimal-gb", args.ram_decimal_gb
    elif args.ram_gib is not None:
        flag, value = "--ram-gib", args.ram_gib
    else:
        flag = "--ram-gb" if args.ram_gb is not None else None
        value = args.ram_gb if flag else 4
        print(f"Cảnh báo: {flag or 'Không có cờ RAM, mặc định'} dùng {value} GiB. "
              "Dùng --ram-gib cho GiB hoặc --ram-decimal-gb cho GB thập phân.", file=sys.stderr)
    return ram_details(flag, value)


def ram_details(flag, value):
    unit = "GB" if flag == "--ram-decimal-gb" else "GiB"
    size = value * (10**9 if unit == "GB" else 2**30)
    note = f"{flag or 'Mặc định (không có cờ RAM)'} {value} {unit} = {size} byte, làm tròn lên MiB"
    return {"ram_flag": flag, "ram_value": value, "ram_unit": unit, "ram_bytes": size, "unit_note": note}


class AdvisorParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes malformed arguments, which may contain private data.
        self.exit(2, "Tham số không hợp lệ. Dùng --help để xem hướng dẫn.\n")


def main(argv=None):
    parser = AdvisorParser(allow_abbrev=False, description="AI-001 chọn máy ngoại tuyến (chỉ mô phỏng)")
    parser.add_argument("--machines", type=Path)
    ram = parser.add_mutually_exclusive_group()
    ram.add_argument("--ram-decimal-gb", type=int, help="1 GB = 1000000000 byte")
    ram.add_argument("--ram-gib", type=int, help="1 GiB = 1024 MiB, mặc định 4 GiB khi bỏ cờ RAM")
    ram.add_argument("--ram-gb", type=int, help=RAM_UNIT_NOTE + ", cờ cũ")
    parser.add_argument("--minutes", type=int, default=30)
    parser.add_argument("--headroom-percent", type=int, default=HEADROOM_PERCENT)
    parser.add_argument("--max-cost-microunits", type=int, default=0)
    parser.add_argument("--now", help="Thời điểm ISO có múi giờ, mặc định dùng đồng hồ hệ thống")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--history", type=Path, help="Ghi thêm quyết định vào SQLite cục bộ")
    parser.add_argument("--show-history", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.show_history:
            if not args.history:
                raise ValueError("--history required")
            print(json.dumps(read_history(args.history), ensure_ascii=False))
            return 0
        if not args.machines:
            raise ValueError("--machines required")
        now = datetime.fromisoformat(args.now) if args.now is not None else now_utc()
        if now.tzinfo is None:
            raise ValueError("--now needs timezone")
        ram = ram_input(args)
        mib = -(-ram["ram_bytes"] // BYTES_PER_MIB)
        job = Job(ram_mib=mib, minutes=args.minutes,
                  headroom_percent=args.headroom_percent, max_cost_microunits=args.max_cost_microunits)
        result = recommend(load_machines(args.machines), job, now.astimezone(timezone.utc))
        result["job"].update(ram)
        if args.history:
            record_decision(args.history, result)
        print(json.dumps(result, ensure_ascii=False) if args.json else render_vi(result))
        return 0
    except (OverflowError, OSError, ValueError, sqlite3.Error):
        print(json.dumps({"error": "invalid_input_or_database"}) if args.json else "Dữ liệu đầu vào hoặc cơ sở dữ liệu không hợp lệ.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
