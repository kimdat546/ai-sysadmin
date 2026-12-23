"""Read-only advice from the INFRA-40 contract. No allocation or execution path."""
import argparse
import json
import time
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app import advisor, capacity_pressure
from app.capacity_advice import parse_request
from app.contracts import Strict
from app.json_input import strict_json
from app.machine_evidence import Epoch, MachineWindow, MAX_EXPORT_BYTES, ROSTER, UnknownCost

SAFE = 2**53 - 1
Bytes = Annotated[int, Field(ge=0, le=SAFE)]
MAX_AGE = 420
DISK_MIN_BYTES = 20_000_000_000  # placement::classify, SI GB
# Local policy, independent of the MCP roster or any provider billing data.
OWNER_FIXED_RENTAL_MACHINES = frozenset({"mac", "thinkpad-e480", "vps"})
RANK = {"low": 0, "medium": 1, "unknown": 2, "high": 3}
MISSING = {"no_status_row", "ambiguous_status", "invalid_time", "future_sample", "invalid_status"}
METRICS = ("cpu_used_pct", "ram_total_bytes", "ram_available_bytes", "root_available_bytes")
INVALID = ("missing_or_invalid_cpu", "missing_or_invalid_ram_total",
           "missing_or_invalid_ram_available", "missing_or_invalid_root_available")


class Latest(Strict):
    observed_utc_s: Epoch | None
    age_s: Bytes | None
    freshness: Literal["fresh", "stale", "missing"]
    cpu_used_pct: Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)] | None
    ram_total_bytes: Annotated[int, Field(ge=1, le=SAFE)] | None
    ram_available_bytes: Bytes | None
    root_available_bytes: Bytes | None
    reasons: list[str] = Field(max_length=5)

    def consistent_at(self, cutoff):
        metrics = [getattr(self, k) for k in METRICS]
        if self.observed_utc_s is None:
            return (self.age_s is None and self.freshness == "missing" and all(v is None for v in metrics)
                    and len(self.reasons) == 1 and self.reasons[0] in MISSING)
        age = cutoff - self.observed_utc_s
        reasons = (["stale_sample"] if age > MAX_AGE else []) + [
            why for why, v in zip(INVALID, metrics, strict=True) if v is None]
        return (age >= 0 and self.age_s == age and self.freshness == ("fresh" if age <= MAX_AGE else "stale")
                and len(self.reasons) == len(reasons) and set(self.reasons) == set(reasons)
                and (self.ram_available_bytes is None or (self.ram_total_bytes is not None
                     and self.ram_available_bytes <= self.ram_total_bytes)))


class Machine(Strict):
    machine_id: Literal["mac", "thinkpad-e480", "vps"]
    latest: Latest
    window_24h: MachineWindow  # the machine_evidence v1 parser from PR #3
    ram_allocatable_bytes: None


class Quota(Strict):
    status: Literal["unknown"]


class Capacity(Strict):
    kind: Literal["infra.machine_capacity"]
    version: Annotated[int, Field(ge=1, le=1)]
    evaluated_at_utc_s: Epoch
    machines: list[Machine] = Field(min_length=3, max_length=3)
    cost: UnknownCost
    quota: Quota
    reserved: bool
    execution_authorized: bool

    @model_validator(mode="after")
    def consistent(self):
        if (self.reserved or self.execution_authorized or tuple(r.machine_id for r in self.machines) != ROSTER
                or any(m.window_24h.machine_id != m.machine_id or not m.latest.consistent_at(self.evaluated_at_utc_s)
                       for m in self.machines)):
            raise ValueError("inconsistent machine capacity")
        return self


def parse(raw, *, cached=False):
    report = Capacity.model_validate_json(strict_json(raw, max_bytes=MAX_EXPORT_BYTES))
    rows = []
    for m in report.machines:
        w = m.window_24h
        history = w.model_copy(update={"pressure_reasons": capacity_pressure.codes(w.pressure_reasons, cached=cached),
                                       "unknown_signals": []})
        rows.append(m.model_copy(update={"window_24h": history}))
    return report.model_copy(update={"machines": rows})


def read_file(path):
    with path.open("rb") as f:
        return parse(f.read(MAX_EXPORT_BYTES + 1))


_FRESH_VI = {"fresh": "mới", "stale": "đã cũ", "missing": "thiếu số đo"}
_PRESSURE_VI = {"low": "thấp", "medium": "trung bình", "high": "cao", "unknown": "chưa rõ"}


def _ram_text(value, unit, *, round_up=False):
    if value is None:
        return "chưa rõ"
    divisor = 10**9 if unit == "GB" else 2**30
    cents = (100 * value + (divisor - 1 if round_up else 0)) // divisor
    return f"{cents // 100},{cents % 100:02d} {unit}"


def _local_machine_rental(ranking):
    if not ranking or not OWNER_FIXED_RENTAL_MACHINES.issuperset(ranking):
        return None
    return {"status": "no_additional_rental", "machine_ids": list(ranking),
            "source": {"kind": "owner_confirmation", "date": "2026-12-23"},
            "excludes": ["electricity", "paid_services_called_by_task"]}


class ByteDemand(Strict):
    """Exact bytes for offline callers whose jobs may need less than one GB."""
    ram_bytes: Annotated[int, Field(gt=0, le=SAFE)]
    minutes: Annotated[int, Field(gt=0, le=10080)]


def capacity_job(ram_bytes, minutes):
    """Round to whole MiB once and apply the shared advisor reserve."""
    return advisor.Job(ram_mib=-(-ram_bytes // advisor.BYTES_PER_MIB), minutes=minutes)


def advise(report, question, *, now):
    if isinstance(question, ByteDemand):
        detail = {"ram_bytes": question.ram_bytes, "ram_unit": "GB"}
        minutes = question.minutes
    else:
        request = parse_request(question, allow_hours=True)
        if not request:
            raise ValueError("invalid RAM/duration question")
        detail, minutes = request
    mib = advisor.BYTES_PER_MIB
    job = capacity_job(detail["ram_bytes"], minutes)
    required = job.required_mib * mib
    rows = []
    for m in report.machines:
        sample = m.latest
        w = m.window_24h
        pressure = w.pressure_at_reference
        age = None if sample.observed_utc_s is None else now - sample.observed_utc_s
        if report.evaluated_at_utc_s > now or (age is not None and age < 0):
            freshness, why = "missing", "báo cáo hoặc quan sát ở tương lai"
            age = None
        elif age is None:
            freshness, why = "missing", "thiếu mẫu máy hợp lệ"
        elif age > MAX_AGE:
            freshness, why = "stale", "mẫu quá 420 giây"
        else:
            freshness, why = "fresh", None
        minimum = w.observations.ram_available_min_bytes
        # A partial minimum is descriptive only; never call it a 24h floor.
        c = w.coverage
        covered = (c.reason == "covered" and c.occupied_5m_slots == 288 and c.samples is not None
                   and 288 <= c.samples <= 86400 and c.distinct_samples == c.samples
                   and c.max_gap_s is not None and 1 <= c.max_gap_s <= 420 and not w.evidence_holds
                   and w.cpu_ram_evidence == "sufficient" and w.observations.cpu_ram_slots == 288
                   and w.observations.cpu_avg_pct is not None
                   and w.latest_in_window_utc_s is not None
                   and 0 <= report.evaluated_at_utc_s - w.latest_in_window_utc_s < 300
                   and minimum is not None and w.observations.ram_total_max_bytes is not None
                   and minimum <= w.observations.ram_total_max_bytes)
        value = sample.ram_available_bytes if freshness != "missing" else None
        disk = sample.root_available_bytes if freshness != "missing" else None
        if why is None:
            if value is None:
                why = "thiếu RAM khả dụng"
            elif value < required:
                why = "không đủ RAM sau dự phòng"
            elif disk is None:
                why = "thiếu số đo đĩa trống"
            elif disk < DISK_MIN_BYTES:
                why = "đĩa trống dưới 20 GB"
            elif minutes > 60:
                if {pressure, w.window_pressure} & {"unknown", "high"}:
                    why = "áp lực 24 giờ cao hoặc chưa rõ, không xét cho việc dài"
                elif not covered:
                    why = "thiếu bằng chứng RAM trong đủ 24 giờ"
                elif minimum < required:
                    why = "RAM thấp nhất 24 giờ chưa đủ sau dự phòng"
        rows.append(dict(id=m.machine_id, observed_utc_s=sample.observed_utc_s, age_s=age, freshness=freshness,
                         ram_available_bytes=value, cpu_used_pct=sample.cpu_used_pct if freshness != "missing" else None,
                         root_available_bytes=disk, window_min_bytes=minimum, window_comparable=covered,
                         reason=why or "đủ RAM quan sát sau dự phòng và đủ đĩa",
                         pressure_at_reference=pressure, window_pressure=w.window_pressure,
                         pressure_reasons=capacity_pressure.codes(w.pressure_reasons, cached=True), tentative=why is None))
    ranked = sorted((r for r in rows if r["tentative"]), key=lambda r: (
        max(RANK[r["pressure_at_reference"]], RANK[r["window_pressure"]]),
        not (r["window_comparable"] and r["window_min_bytes"] >= required),
        -r["ram_available_bytes"], r["id"]))
    ranking = [r["id"] for r in ranked]
    rental = _local_machine_rental(ranking)
    unit = detail["ram_unit"]
    lines = [f'{_ram_text(detail["ram_bytes"], unit)} RAM trong {minutes} phút: '
             f'cần {_ram_text(required, unit, round_up=True)} kể cả dự phòng.',
             ("Ứng viên tạm thời theo thứ tự: " + ", ".join(ranking) + "."
              if ranked else "Chưa có ứng viên tạm thời.")]
    for r in rows:
        age = "tuổi chưa rõ" if r["age_s"] is None else f'{r["age_s"]} giây'
        current = _ram_text(r["ram_available_bytes"], unit)
        minimum = _ram_text(r["window_min_bytes"], unit)
        cpu = "chưa rõ" if r["cpu_used_pct"] is None else f'{r["cpu_used_pct"]:g}%'.replace(".", ",")
        hist = ("đủ sau dự phòng" if r["window_min_bytes"] >= required else "dưới mức cần"
                ) if r["window_comparable"] else "chưa đủ bằng chứng 24 giờ"
        warnings = []
        if r["pressure_at_reference"] != "low":
            warnings.append(f'áp lực xấu nhất trong 24 giờ: {_PRESSURE_VI[r["pressure_at_reference"]]}')
        if r["window_pressure"] != "low" and r["window_pressure"] != r["pressure_at_reference"]:
            warnings.append(f'áp lực trong cửa sổ quan sát: {_PRESSURE_VI[r["window_pressure"]]}')
        if r["pressure_reasons"]:
            warnings.append(", ".join(capacity_pressure.describe(code) for code in r["pressure_reasons"]))
        if r["tentative"] and r["window_min_bytes"] is not None and r["window_min_bytes"] < required:
            warnings.append("RAM từng xuống dưới mức cần; đọc lại số liệu ngay trước khi chạy")
        warning = " Cảnh báo: " + "; ".join(warnings) + "." if warnings else ""
        pressure_note = " Áp lực xấu nhất trong 24 giờ: thấp." if r["pressure_at_reference"] == "low" else ""
        lines.append(f'{r["id"]}: RAM trống {current} ({_FRESH_VI[r["freshness"]]}, {age}); '
                     f'CPU đã dùng {cpu}; đĩa trống {_ram_text(r["root_available_bytes"], "GB")}; {r["reason"]}. '
                     f'RAM thấp nhất đã quan sát trong 24 giờ: {minimum} ({hist}).{pressure_note}{warning}')
    if rental is not None:
        lines.append("Không phát sinh tiền thuê máy thêm khi chạy trên các ứng viên nêu trên. "
                     "Tiền điện chưa đo; kết luận này không bao gồm dịch vụ trả phí mà tác vụ tự gọi.")
    lines.append(f"Không bảo đảm RAM trong {minutes} phút, không giữ chỗ hay cấp quyền chạy.")
    return dict(text="\n".join(lines), evaluated_at_utc_s=report.evaluated_at_utc_s, as_of_utc_s=now,
                candidates=rows, ranking=ranking, local_machine_rental=rental, requested_bytes=detail["ram_bytes"],
                required_with_headroom_bytes=required, cost=report.cost.model_dump(), quota=report.quota.model_dump(),
                reserved=False, execution_authorized=False)


def main(argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("question")
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--file", type=Path)
    sources.add_argument("--mcp-url", help="URL HTTPS /mcp đã được chủ xác minh")
    parser.add_argument("--allow-network", action="store_true", help="Cho phép đúng một lần đọc qua MCP")
    parser.add_argument("--replay-at", type=int, help="Mốc UTC giả lập, chỉ cho mẫu ngoại tuyến")
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    from app import capacity_mcp
    try:
        if args.mcp_url is not None:
            if args.replay_at is not None or not parse_request(args.question, allow_hours=True):
                raise ValueError("invalid live options")
            report = capacity_mcp.fetch(args.mcp_url, allow_network=args.allow_network)
        else:
            if args.allow_network:
                raise ValueError("invalid offline options")
            report = read_file(args.file)
        now = int(time.time()) if args.replay_at is None else args.replay_at
        result = advise(report, args.question, now=now)
        result["source"] = "mcp_or_private_cache" if args.mcp_url is not None else "offline_file"
    except capacity_mcp.Unavailable as e:
        print(f"Chưa lấy được dữ liệu ({e}). Không gửi lại tự động.")
        return 2
    except (ValueError, OSError):
        print("Chưa lấy được dữ liệu: tệp hoặc yêu cầu không hợp lệ.")
        return 2
    print(result["text"] if args.text else json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
