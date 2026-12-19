"""Read one synthetic batch in memory. No collector or persistent state."""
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


class Batch(Strict):
    hosts: tuple[Slug, ...] = Field(min_length=1, max_length=1000)
    providers: tuple[Slug, ...] = Field(max_length=1000)
    signals: tuple[Signal, ...] = Field(max_length=1000)
    costs: tuple[Cost, ...] = Field(max_length=1000)
    quotas: tuple[Quota, ...] = Field(max_length=1000)


def bucket(row):
    dimension = (row.currency, row.category) if isinstance(row, Cost) else (row.unit,)
    return (row.source_ref, row.provider, row.project, row.period_start, row.period_end, *dimension)


def latest(rows, now):
    """One stable id per series. Check conflicts even in superseded samples."""
    seen = {}
    selected = {}
    for row in rows:
        if row.source != "fixture" or row.observed_at > now:
            raise ValueError("invalid source or time")
        key = row.id, row.observed_at
        if seen.setdefault(key, row) != row:
            raise ValueError("conflicting observations")
        previous = selected.get(row.id)
        if previous and not isinstance(row, Signal) and bucket(previous) != bucket(row):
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
        status = "quá hạn"
    elif row.event == "disconnected":
        status = "mất kết nối"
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
            remaining = UNKNOWN if UNKNOWN in (used, limit) else limit - used
            yield f"  {row.unit} đã dùng {used}, hạn mức {limit}, còn lại {remaining}"
        for item in group:
            detail = f"  {item.id} · {origin(item)}"
            if isinstance(item, Cost):
                credit = UNKNOWN if item.credit_microunits is None else item.credit_microunits
                expiry = EXPIRY[view(item, now)["credit_expiry_status"]]
                date = item.credit_expires_at.isoformat() if item.credit_expires_at else UNKNOWN
                detail += f" · credit {credit} ({expiry}, hạn {date})"
            yield detail


def report(path: Path, *, now):
    current = TypeAdapter(UtcTimestamp).validate_python(now)
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    batch = Batch.model_validate_json(strict_json(raw, max_bytes=MAX_BYTES))
    ids = batch.hosts + batch.providers
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate resource")
    costs = latest(batch.costs, current)
    quotas = latest(batch.quotas, current)
    context = Context(costs=tuple(costs.values()), quotas=tuple(quotas.values()))
    validate_references(context, [{"type": "provider", "id": p} for p in batch.providers])
    signals = latest(batch.signals, current)
    if signals.keys() - set(batch.hosts):
        raise ValueError("unknown host")
    lines = [f"Mô phỏng chỉ đọc · {current.isoformat()} · không cấp quyền",
             "Heartbeat (15 phút)"]
    lines.extend(heartbeat(host, signals.get(host), current) for host in batch.hosts)
    for label, rows in (("Chi phí", costs), ("Hạn mức", quotas)):
        lines.append(label)
        lines.extend(finances(rows, current) if rows else [UNKNOWN])
    return "\n".join(lines)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Tham số hoặc dữ liệu mô phỏng không hợp lệ.\n")


def main(argv=None):
    parser = Parser(allow_abbrev=False, description="Báo cáo mô phỏng chỉ đọc")
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--now", required=True, help="Thời điểm UTC")
    args = parser.parse_args(argv)
    try:
        result = report(args.fixture, now=args.now)
    except (OSError, ValueError):
        parser.error("invalid input")
    print(result)


if __name__ == "__main__":
    main()
