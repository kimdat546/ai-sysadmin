"""Read one fixture or sanitized manual financial snapshot in memory."""
import argparse
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
from typing import Literal

from pydantic import Field, TypeAdapter

from app.contracts import Context, Cost, Observation, Quota, Strict, validate_references, view
from app.json_input import strict_json
from app.registry import MAX_BYTES, Slug, UtcTimestamp

TTL = timedelta(minutes=15)
UNKNOWN = "chưa biết"
CATEGORY = {"fixed": "cố định", "variable": "phát sinh", "unknown": UNKNOWN}
EXPIRY = {"expired": "hết hạn", "not_expired": "chưa hết hạn", "unknown": UNKNOWN}


class Signal(Observation):
    # id is the host, not a unique delivery identifier.
    event: Literal["heartbeat", "disconnected"]


class Charge(Cost):
    kind: Literal["detail"]
    charge_ref: Slug
    credit_scope: Slug | None


class Pool(Quota):
    pool_ref: Slug


class Finance(Strict):
    providers: tuple[Slug, ...] = Field(max_length=1000)
    costs: tuple[Charge, ...] = Field(max_length=1000)
    quotas: tuple[Pool, ...] = Field(max_length=1000)


class Batch(Finance):
    hosts: tuple[Slug, ...] = Field(min_length=1, max_length=1000)
    signals: tuple[Signal, ...] = Field(max_length=1000)


def bucket(row):
    if isinstance(row, Signal):
        return (row.source_ref,)
    dimension = ((row.currency, row.category) if isinstance(row, Charge)
                 else (row.unit, row.pool_ref))
    return (row.source_ref, row.provider, row.project, row.period_start, row.period_end, *dimension)


def latest(rows, now, *, source="fixture"):
    """One stable id per series. Check conflicts even in superseded samples."""
    seen = {}
    selected = {}
    owners = {}
    credits = {}
    for row in rows:
        if row.source != source or row.observed_at > now:
            raise ValueError("invalid source or time")
        if isinstance(row, Charge):
            if owners.setdefault(row.charge_ref, row.id) != row.id:
                raise ValueError("multiple ids for one charge")
            if row.credit_scope is not None and credits.setdefault(row.credit_scope, row.id) != row.id:
                raise ValueError("repeated credit scope")
        if isinstance(row, Pool) and owners.setdefault(row.pool_ref, row.id) != row.id:
            raise ValueError("multiple ids for one pool")
        key = row.id, row.observed_at
        if seen.setdefault(key, row) != row:
            raise ValueError("conflicting observations")
        previous = selected.get(row.id)
        if previous and (bucket(previous) != bucket(row) or
                         isinstance(row, Charge) and
                         (previous.charge_ref, previous.credit_scope) != (row.charge_ref, row.credit_scope)):
            raise ValueError("ambiguous series")
        if previous is None or row.observed_at > previous.observed_at:
            selected[row.id] = row
    return selected


def origin(row):
    return f"{row.source}/{row.source_ref} @ {row.observed_at.isoformat()}"


def heartbeat(host, row, now):
    if row is None:
        return f"{host} — {UNKNOWN} (không có mẫu)"
    if now - row.observed_at > TTL:
        status = "quá hạn, kết nối chưa biết"
    elif row.event == "disconnected":
        status = "mất kết nối (sự kiện mô phỏng)"
    else:
        status = "còn mới"
    return f"{host} — {status} ({row.event}, {origin(row)})"


def total(rows, field):
    values = [getattr(row, field) for row in rows]
    return UNKNOWN if None in values else sum(values)


def finances(rows, now):
    groups = defaultdict(list)
    for key in sorted(rows):
        row = rows[key]
        ambiguous = row.project is None or (isinstance(row, Cost) and row.category == "unknown")
        groups[bucket(row), row.observed_at, row.id if ambiguous else None].append(row)
    for group in groups.values():
        row = group[0]
        info = view(row, now)
        period = "đã kết thúc" if info["period_status"] == "ended" else "đang diễn ra"
        age = "quá hạn" if info["freshness"] == "stale" else "còn mới"
        yield (f"{row.provider} / {row.project or UNKNOWN} "
               f"[{row.period_start.isoformat()}, {row.period_end.isoformat()}) {period}, {age}")
        if isinstance(row, Cost):
            yield (f"  {CATEGORY[row.category]} (micro-{row.currency}) "
                   f"đã lập hóa đơn {total(group, 'billed_microunits')}, "
                   f"tích lũy {total(group, 'accrued_microunits')}, "
                   f"ước tính {total(group, 'estimated_microunits')}")
        else:
            used, limit = total(group, "used"), total(group, "included")
            current = info["freshness"] == "fresh" and info["period_status"] == "active"
            remaining = limit - used if current and UNKNOWN not in (used, limit) else UNKNOWN
            yield f"  Quỹ {row.pool_ref}"
            yield f"  {row.unit} đã dùng {used}, hạn mức {limit}, còn lại {remaining}"
        for item in group:
            detail = f"  {item.id} · {origin(item)}"
            if isinstance(item, Charge):
                detail += f" · khoản {item.charge_ref} · phạm vi {item.credit_scope or UNKNOWN}"
                credit = (UNKNOWN if item.credit_microunits is None or item.credit_scope is None
                          else item.credit_microunits)
                expiry = EXPIRY[view(item, now)["credit_expiry_status"]]
                date = item.credit_expires_at.isoformat() if item.credit_expires_at else UNKNOWN
                detail += f" · credit {credit} ({expiry}, hạn {date})"
            yield detail


def financial_rows(batch, current, source):
    if len(set(batch.providers)) != len(batch.providers):
        raise ValueError("duplicate provider")
    costs = latest(batch.costs, current, source=source)
    quotas = latest(batch.quotas, current, source=source)
    context = Context(costs=tuple(costs.values()), quotas=tuple(quotas.values()))
    validate_references(context, [{"type": "provider", "id": p} for p in batch.providers])
    return costs, quotas


def report(path: Path, *, now, manual=False):
    current = TypeAdapter(UtcTimestamp).validate_python(now)
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    batch = (Finance if manual else Batch).model_validate_json(strict_json(raw, max_bytes=MAX_BYTES))
    hosts = () if manual else batch.hosts
    ids = hosts + batch.providers
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate resource")
    source = "sanitized-export" if manual else "fixture"
    costs, quotas = financial_rows(batch, current, source)
    signals = latest(() if manual else batch.signals, current)
    if signals.keys() - set(hosts):
        raise ValueError("unknown host")
    lines = [f"Mô phỏng chỉ đọc · {current.isoformat()} · không cấp quyền",
             "Heartbeat (15 phút)"]
    lines.extend(heartbeat(host, signals.get(host), current) for host in hosts)
    if manual:
        lines = [f"Bản ghi thủ công · {current.isoformat()} · chưa xác minh billing · không cấp quyền"]
    for label, rows in (("Chi phí", costs), ("Hạn mức", quotas)):
        lines.append(label)
        lines.extend(finances(rows, current) if rows else [UNKNOWN])
        if rows:
            missing = set(batch.providers) - {row.provider for row in rows.values()}
            lines.extend(f"{provider} — {UNKNOWN}" for provider in sorted(missing))
    return "\n".join(lines)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Tham số hoặc dữ liệu mô phỏng không hợp lệ.\n")


def main(argv=None):
    parser = Parser(allow_abbrev=False, description="Báo cáo mô phỏng chỉ đọc")
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--manual-finance", action="store_true")
    parser.add_argument("--now", required=True, help="Thời điểm UTC")
    args = parser.parse_args(argv)
    try:
        result = report(args.fixture, now=args.now, manual=args.manual_finance)
    except (OSError, ValueError):
        parser.error("invalid input")
    print(result)


if __name__ == "__main__":
    main()
