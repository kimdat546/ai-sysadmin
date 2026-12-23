"""Read the bounded, offline Infrastructure M6 wire projection, not current capacity."""
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter, field_validator

from app import advisor
from app.contracts import Strict
from app.json_input import strict_json
from app.placement import Node, Request, schedule
from app.registry import UtcTimestamp

SOURCE = "offline_unattested_m6_aggregate"
ROSTER = ("mac", "thinkpad-e480", "vps")
MAX_EXPORT_BYTES = 65_536
STEP = 300
SLOTS = 288
MAX_GAP = 420
UInt = Annotated[int, Field(ge=0, le=2**64 - 1)]
Epoch = Annotated[int, Field(ge=1_700_000_000, le=253_402_300_799)]
Pressure = Literal["low", "medium", "high", "unknown"]
Strings = Annotated[list[Annotated[str, Field(max_length=256)]], Field(max_length=32)]


class Window(Strict):
    duration_s: Annotated[int, Field(ge=86400, le=86400)]
    slot_s: Annotated[int, Field(ge=STEP, le=STEP)]
    required_slots: Annotated[int, Field(ge=SLOTS, le=SLOTS)]
    provisional: bool


class Coverage(Strict):
    reason: Literal["covered", "expected_node_absent", "missing_window_metadata",
                    "inconsistent_window", "stale_or_future_window", "future_or_unknown_samples",
                    "missing_count", "no_samples", "duplicate_or_unknown_timestamps",
                    "incomplete_slots", "missing_time_metadata", "stale_or_uncovered_edges",
                    "invalid_or_excessive_gap"]
    samples: UInt | None
    distinct_samples: UInt | None
    occupied_5m_slots: UInt | None
    max_gap_s: UInt | None


class Observations(Strict):
    cpu_avg_pct: Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)] | None
    ram_total_max_bytes: Annotated[int, Field(gt=0, le=2**64 - 1)] | None
    ram_available_min_bytes: UInt | None
    ram_allocatable_bytes: None
    cpu_ram_slots: Annotated[int, Field(ge=0, le=SLOTS)] | None


class MachineWindow(Strict):
    machine_id: Literal["mac", "thinkpad-e480", "vps"]
    latest_in_window_utc_s: Epoch | None
    coverage: Coverage
    observations: Observations
    cpu_ram_evidence: Literal["sufficient", "insufficient"]
    pressure_at_reference: Pressure
    window_pressure: Pressure
    pressure_reasons: Strings
    unknown_signals: Strings
    evidence_holds: list[Literal["window_incomplete", "zero_ram_conflicts_with_band",
                                 "missing_cpu_ram_evidence"]] = Field(max_length=3)


class UnknownCost(Strict):
    status: Literal["unknown"]
    incremental_usd: None


class Export(Strict):
    kind: Literal["infra.placement.machine_evidence"]
    version: Annotated[int, Field(ge=1, le=1)]
    source: Literal["offline_unattested_m6_aggregate"]
    evaluated_at_utc_s: Epoch
    evaluation_clock: Literal["system_utc", "replay"]
    query_cutoff_utc_s: Epoch | None
    status: Literal["reported"]
    window: Window
    machines: list[MachineWindow] = Field(min_length=3, max_length=3)
    cost: UnknownCost
    reserved: bool
    execution_authorized: bool

    @field_validator("reserved", "execution_authorized")
    @classmethod
    def no_authority(cls, value):
        if value:
            raise ValueError("export is observation only")
        return value

    @field_validator("machines")
    @classmethod
    def roster(cls, machines):
        if tuple(row.machine_id for row in machines) != ROSTER:
            raise ValueError("unexpected or duplicate machine")
        return machines


REASONS = {
    "window_time": "giờ của báo cáo hoặc cửa sổ đã cũ, thiếu hay ở tương lai",
    "coverage": "chưa chứng minh đủ 288 ô 5 phút trong 24 giờ",
    "cpu_ram": "thiếu hoặc mâu thuẫn số đo CPU/RAM trong cửa sổ",
    "pressure": "áp lực trong cửa sổ không thấp hoặc chưa rõ",
}


def _observation(report, row, now, job, requested_bytes):
    c, obs = row.coverage, row.observations
    cutoff, last, evaluated = report.query_cutoff_utc_s, row.latest_in_window_utc_s, report.evaluated_at_utc_s
    reasons = []
    if (cutoff is None or not 0 <= evaluated - cutoff <= STEP
            or not timedelta(0) <= now - datetime.fromtimestamp(evaluated, UTC) <= timedelta(seconds=STEP)
            or not timedelta(0) <= now - datetime.fromtimestamp(cutoff, UTC) <= timedelta(seconds=STEP)):
        reasons.append("window_time")
    if (report.window.provisional or c.reason != "covered" or c.samples is None
            or not SLOTS <= c.samples <= 86400 or c.distinct_samples != c.samples
            or c.occupied_5m_slots != SLOTS or c.max_gap_s is None or not 1 <= c.max_gap_s <= MAX_GAP
            or last is None or cutoff is None or not 0 <= cutoff - last < STEP
            or not 0 <= evaluated - last <= STEP
            or not timedelta(0) <= now - datetime.fromtimestamp(last, UTC) <= timedelta(seconds=STEP)):
        reasons.append("coverage")
    minimum = obs.ram_available_min_bytes
    if (row.cpu_ram_evidence != "sufficient" or row.evidence_holds or obs.cpu_ram_slots != SLOTS
            or obs.cpu_avg_pct is None or minimum is None or obs.ram_total_max_bytes is None
            or minimum > obs.ram_total_max_bytes
            or (minimum == 0 and row.window_pressure != "high")):
        reasons.append("cpu_ram")
    if row.window_pressure != "low" or row.pressure_at_reference != "low":
        reasons.append("pressure")
    return dict(cutoff_utc_s=cutoff, latest_in_window_utc_s=last,
                ram_available_min_bytes=minimum, cpu_used_avg_pct=obs.cpu_avg_pct,
                window_pressure=row.window_pressure, ram_meets_request=None if reasons else minimum >= requested_bytes,
                ram_meets_request_with_headroom=None if reasons else minimum >= job.required_mib * advisor.BYTES_PER_MIB,
                reasons=reasons)


def plan(args, job, requested_bytes):
    """Feed the existing placement gates only what v1 can actually establish."""
    if args.evidence or args.finance:
        raise ValueError("cannot join v1 history to snapshot sidecars")
    with args.machine_evidence.open("rb") as stream:
        raw = stream.read(MAX_EXPORT_BYTES + 1)
    report = Export.model_validate_json(strict_json(raw, max_bytes=MAX_EXPORT_BYTES))
    now = TypeAdapter(UtcTimestamp).validate_python(args.now)
    # evaluated_at is when the export was assessed, not a live observation.
    # All inputs to current-capacity/authority/price gates stay unknown.
    nodes = tuple(Node(id=r.machine_id, source="sanitized-export", source_ref="m6-machine-evidence",
                       observed_at=datetime.fromtimestamp(report.evaluated_at_utc_s, UTC),
                       status="unknown", access="unknown", privacy="unknown", cost=advisor.CostModel(basis="unknown"),
                       ram_available_mib=None, window_minutes=None, free_cpu=None, disk_free_mib=None,
                       oom_last_15m=None) for r in report.machines)
    result = schedule(Request(job=job, nodes=nodes, cpu=args.cpu, disk_mib=args.disk_mib,
                              privacy=args.privacy), now)
    result.update(source=report.source, clock="replay", billing_verified=False, reserved=False,
                  execution_authorized=False, cost=report.cost.model_dump(), evaluated_at_utc_s=report.evaluated_at_utc_s)
    for row, record in zip(result["candidates"], report.machines, strict=True):
        row["window_24h"] = _observation(report, record, now, job, requested_bytes)
    return result
