"""Dashboard telemetry → placement → optional minimal decision history. Never runs jobs."""
import json
import sqlite3
import subprocess
from datetime import timedelta
from pathlib import Path
from typing import Literal

from pydantic import Field, TypeAdapter

from app import advisor, dashboard, incidents
from app.contracts import Observation, TELEMETRY_TTL, telemetry_freshness, view
from app.json_input import strict_json
from app.monitor import Finance, financial_rows, quota_remaining
from app.placement import Node, Request, diagnostics, finalize, schedule
from app.registry import Count, MAX_BYTES, Slug, UtcTimestamp, now_utc


class EvidenceError(ValueError):
    """A public failure category, without paths or contents of input files."""


class LiveNode(Node):
    # The generic placement file parser must not accept a "live" claim.
    source: Literal["live"]


class Limits(Observation):
    """Local evidence for a single sample. Never accepted on the live path."""
    event: Literal["heartbeat", "disconnected", "unknown"] = "unknown"
    access: Literal["allow", "deny", "unknown"] = "unknown"
    window_end: UtcTimestamp | None = None
    free_cpu: Count | None = None
    oom_last_15m: Count | None = None
    privacy: Literal["private", "public", "unknown"] = "unknown"
    cost: advisor.CostModel = advisor.CostModel(basis="unknown")
    provider: Slug
    project: Slug
    finance_ref: Slug
    pool_ref: Slug
    charge_ref: Slug


class Evidence(advisor.Strict):
    limits: tuple[Limits, ...] = Field(max_length=3)


def _file(path, model):
    with path.open("rb") as stream:
        return model.model_validate_json(strict_json(stream.read(MAX_BYTES + 1), max_bytes=MAX_BYTES))


def _limits(path, samples, source):
    result = {}
    if not path:
        return result
    for item in _file(path, Evidence).limits:
        if (item.source != source or item.id not in samples or item.id in result
                or item.observed_at != samples[item.id].observed_at):
            raise ValueError("unbound limits")
        result[item.id] = item
    return result


def _node(sample, limits, source, now, index):
    live = source == "live"
    status = "unknown"
    window = None
    if limits:
        if limits.window_end:
            window = max(0, (limits.window_end - now) // timedelta(minutes=1))
        if telemetry_freshness(now - sample.observed_at) == "fresh":
            status = {"heartbeat": "online", "disconnected": "offline", "unknown": "unknown"}[limits.event]
    return (LiveNode if live else Node)(
        id=f"node-{index}" if live else sample.node, source=source, source_ref="dashboard-machines",
        observed_at=sample.observed_at, status=status, window_minutes=window,
        ram_available_mib=dashboard.available_mib(sample.memory_bytes),
        disk_free_mib=dashboard.available_mib(sample.root_bytes),
        access=limits.access if limits else "unknown", privacy=limits.privacy if limits else "unknown",
        cost=limits.cost if limits else advisor.CostModel(basis="unknown"),
        free_cpu=limits.free_cpu if limits else None, oom_last_15m=limits.oom_last_15m if limits else None,
    )


def _finance(row, limits, charges, pools, now, minutes):
    reasons = row["reasons"]
    charge = charges.get(limits.charge_ref) if limits else None
    pool = pools.get(limits.pool_ref) if limits else None
    end = now + timedelta(minutes=minutes)
    for name, item in (("billing", charge), ("quota", pool)):
        if item is None:
            reasons.append(name + "_unknown")
            row[name] = None
            continue
        if (item.source_ref, item.provider, item.project) != (limits.finance_ref, limits.provider, limits.project):
            raise EvidenceError("finance_scope")
        info = view(item, now)
        row[name] = info
        if info["freshness"] != "fresh":
            reasons.append(name + "_stale")
        if info["period_status"] != "active" or end > item.period_end:
            reasons.append(name + "_period")
    if charge:
        expected = {"fixed_sunk": "fixed", "metered": "variable"}.get(limits.cost.basis)
        if charge.billed_microunits is None:
            reasons.append("billing_unknown")
        if charge.currency != limits.cost.currency or charge.category != expected:
            reasons.append("billing_mismatch")
        # This version supports one applicable charge per project. A fixed line
        # cannot conceal another current line with unknown marginal cost.
        if any(other != charge and other.provider == charge.provider
               and other.project in (None, charge.project) and other.period_end > now
               and other.category != "fixed" for other in charges.values()):
            reasons.append("billing_ambiguous")
    if pool:
        row["quota"]["remaining"] = None
        if pool.unit != "minutes":
            reasons.append("quota_unit")
        elif pool.used is None or pool.included is None:
            reasons.append("quota_unknown")
        elif "quota_period" not in reasons:
            remaining = quota_remaining(pool, row["quota"])
            row["quota"]["remaining"] = remaining
            if remaining is not None and remaining < minutes:
                reasons.append("quota_insufficient")
    if charge and pool and (charge.period_start, charge.period_end) != (pool.period_start, pool.period_end):
        reasons.append("period_mismatch")


def pressure_signals(sample):
    return list(incidents.pressure(sample)[0])


def _observations(args):
    live = args.live_ardia is not None
    if live:
        if args.now is not None or args.evidence or args.finance:
            raise ValueError("no replay or manually supplied evidence for live reads")
        raw = dashboard.read_machines(args.live_ardia)
        source = "live"
    else:
        with (args.snapshot or args.fixture).open("rb") as stream:
            raw = stream.read(dashboard.LIMIT + 1)
        source = "fixture" if args.fixture else "sanitized-export"
    now = now_utc() if args.now is None else TypeAdapter(UtcTimestamp).validate_python(args.now)
    try:
        samples = dashboard.devices(raw, now, local=not live)
    except ValueError as exc:
        raise EvidenceError("invalid_samples") from exc
    try:
        limits = _limits(args.evidence, samples, source)
    except ValueError as exc:
        raise EvidenceError("invalid_limits") from exc
    nodes = tuple(_node(s, limits.get(s.node), source, now, i)
                  for i, s in enumerate(samples.values(), 1))
    observations = {node.id: (sample, limits[sample.node].source_ref if sample.node in limits else None)
                    for node, sample in zip(nodes, samples.values(), strict=True)}
    return source, now, nodes, observations, limits


def diagnose(args):
    """Offline incident questions need neither a fictitious job nor a ledger."""
    if args.live_ardia is not None:
        raise ValueError("offline only")
    source, now, nodes, observations, _ = _observations(args)
    rows = []
    for node in nodes:
        sample, ref = observations[node.id]
        freshness = telemetry_freshness(now - node.observed_at)
        rows.append(dict(id=node.id, observed_at=node.observed_at.isoformat(), freshness=freshness,
                         source_ref=node.source_ref, limits_ref=ref,
                         **diagnostics(node, freshness, sample, ref)))
    return dict(source=source, as_of=now.isoformat(), machines=rows, executed=False, execution_enabled=False)


def plan(args, job):
    source, now, nodes, observations, limits = _observations(args)
    try:
        costs, quotas = financial_rows(_file(args.finance, Finance), now, source) if args.finance else ({}, {})
    except ValueError as exc:
        raise EvidenceError("invalid_finance") from exc
    charges = {item.charge_ref: item for item in costs.values()}
    pools = {item.pool_ref: item for item in quotas.values()}
    request = Request(job=job, nodes=nodes, cpu=args.cpu, disk_mib=args.disk_mib, privacy=args.privacy)
    result = schedule(request, now, observations=observations)
    result.update(source=source, clock="system" if args.now is None else "replay",
                  billing_verified=False, execution_enabled=False)
    for row in result["candidates"]:
        sample, ref = observations[row["id"]]
        row["evidence"].update(sample_schema=sample.version, cpu_bp=sample.cpu_bp, limits_ref=ref)
        _finance(row, limits.get(sample.node), charges, pools, now, job.minutes)
        if any(reason.startswith(("billing_", "quota_", "period_")) for reason in row["reasons"]):
            row["cost"].update(estimate_microunits=None, note="Chưa đủ căn cứ về hóa đơn hoặc quota.")
    return finalize(result)


def receipt(result):
    """Keep decision reasons and timestamps, never telemetry or billing payloads."""
    record = {key: result[key] for key in ("mode", "executed", "as_of", "decision", "selected",
                                           "ranking", "source", "clock")}
    record["kind"] = "capacity-v1"
    record["job"] = result["job"].copy()
    for field in ("cpu", "disk_mib", "privacy"):
        record[field] = record["job"].pop(field)
    record["candidates"] = [{key: c[key] for key in ("id", "eligible", "reasons", "observed_at")}
                            for c in result["candidates"]]
    return record


def add_sources(parser, *, offline_only=False):
    inputs = parser.add_mutually_exclusive_group(required=not offline_only)
    if offline_only:
        parser.set_defaults(live_ardia=None)
        inputs.add_argument("--machine-capacity", type=Path, help="Tệp machine_capacity v1, chỉ đọc")
        inputs.add_argument("--machine-evidence", type=Path, help="Bản xuất lịch sử M6 v1, chỉ đọc")
    else:
        inputs.add_argument("--live-ardia", metavar="TAB", help="Tab Dashboard đã đăng nhập, chỉ GET Machines")
    inputs.add_argument("--fixture", type=Path, help="Mảng mẫu Dashboard giả lập")
    inputs.add_argument("--snapshot", type=Path, help="Mảng mẫu Dashboard đã làm sạch")
    parser.add_argument("--evidence", type=Path, help="Quyền, giới hạn và giá theo mẫu máy")
    parser.add_argument("--finance", type=Path, help="Hóa đơn và quota theo kỳ")
    parser.add_argument("--now", help="Phát lại tệp tại mốc UTC")
    parser.add_argument("--cpu", type=int, default=1)
    parser.add_argument("--disk-mib", type=int, default=512)
    parser.add_argument("--privacy", choices=["private", "public"], default="private")


def assess(args, details, minutes):
    job = advisor.Job(ram_mib=-(-details["ram_bytes"] // advisor.BYTES_PER_MIB),
                      minutes=minutes, max_age_seconds=int(TELEMETRY_TTL.total_seconds()))
    if not 1 <= args.cpu <= 1024 or not 1 <= args.disk_mib < 2**31:
        raise ValueError("invalid resource requirements")
    if getattr(args, "machine_evidence", None):
        from app import machine_evidence
        result = machine_evidence.plan(args, job, details["ram_bytes"])
    else:
        result = plan(args, job)
    result["job"].update(details)
    return result


def main(argv=None):
    parser = advisor.AdvisorParser(allow_abbrev=False, description="Kiểm tra capacity, chỉ đề xuất hoặc chờ")
    add_sources(parser)
    ram = parser.add_mutually_exclusive_group(required=True)
    ram.add_argument("--ram-decimal-gb", type=int)
    ram.add_argument("--ram-gib", type=int)
    parser.add_argument("--minutes", type=int, required=True)
    parser.add_argument("--history", type=Path)
    args = parser.parse_args(argv)
    try:
        result = assess(args, advisor.ram_input(args), args.minutes)
        if args.history:
            advisor.record_decision(args.history, receipt(result))
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, OverflowError, sqlite3.Error, subprocess.SubprocessError):
        print(json.dumps({"error": "invalid_or_unavailable", "executed": False}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
