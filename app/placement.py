"""Single-snapshot incident triage and placement. Simulation only."""
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, TypeAdapter, model_validator

from app.advisor import AdvisorParser, Count, Job, Machine, Strict, recommend
from app.contracts import TELEMETRY_TTL, telemetry_freshness
from app.incidents import DISK_RESERVE, RUNBOOK, add_pressure, classify
from app.json_input import strict_json
from app.registry import MAX_BYTES, UtcTimestamp


class Node(Machine):
    observed_at: UtcTimestamp
    free_cpu: Count | None
    disk_free_mib: Count | None
    oom_last_15m: Count | None
    privacy: Literal["public", "private", "unknown"]


class Request(Strict):
    job: Job
    cpu: int = Field(gt=0, le=1024)
    disk_mib: int = Field(gt=0, le=2**31 - 1)
    privacy: Literal["public", "private"]
    nodes: tuple[Node, ...] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique(self):
        if len({n.id for n in self.nodes}) != len(self.nodes):
            raise ValueError("duplicate node")
        if len({n.source for n in self.nodes}) != 1:
            raise ValueError("mixed observation sources")
        return self


def triage(node, now, *, dashboard=False):
    """Keep the previous call signature. All telemetry uses the Machines cutoff."""
    current = TypeAdapter(UtcTimestamp).validate_python(now)
    return diagnostics(node, telemetry_freshness(current - node.observed_at))["incidents"]


def diagnostics(node, freshness, sample=None, limits_ref=None):
    fields = ("status", "oom_last_15m", "disk_free_mib", "ram_available_mib", "free_cpu")
    values = {key: getattr(node, key) for key in fields}
    ref = limits_ref if sample is not None else node.source_ref
    findings = classify(node, freshness, values, limits_ref=ref)
    result = {"incidents": findings}
    if sample is not None:
        result["pressure_sensors"] = add_pressure(findings, node, sample) if freshness == "fresh" else None
    return result


def schedule(request: Request, now, *, dashboard=False, observations=None):
    now = TypeAdapter(UtcTimestamp).validate_python(now)
    result = recommend(request.nodes, request.job, now, telemetry=True)
    result.update(telemetry_ttl_seconds=int(TELEMETRY_TTL.total_seconds()),
                  execution_enabled=False, permissions_are_authorization=False)
    for node, row in zip(request.nodes, result["candidates"], strict=True):
        sample, ref = observations[node.id] if observations is not None else (None, None)
        row.update(diagnostics(node, row["freshness"], sample, ref))
        row["evidence"] = node.model_dump(mode="json", exclude={"cost"})
        reasons = row["reasons"]
        if row["incidents"]:
            reasons.append("incident")
        fresh = row["freshness"] == "fresh"
        if not fresh or node.privacy == "unknown" or (request.privacy == "private" and node.privacy != "private"):
            reasons.append("privacy")
        if not fresh or node.free_cpu is None or node.free_cpu < request.cpu:
            reasons.append("cpu")
        if not fresh or node.disk_free_mib is None or node.disk_free_mib < request.disk_mib + DISK_RESERVE:
            reasons.append("disk_reserve")
    result["job"].update(request.model_dump(exclude={"nodes", "job"}))
    return finalize(result)


def finalize(result):
    """Additional gates can only remove candidates from the advisor ranking."""
    allowed = set()
    for row in result["candidates"]:
        row["eligible"] = not row["reasons"]
        if row["eligible"]:
            allowed.add(row["id"])
    ranking = [name for name in result["ranking"] if name in allowed]
    result.update(ranking=ranking, selected=ranking[0] if ranking else None,
                  decision="recommend" if ranking else "queue")
    return result


def main():
    parser = AdvisorParser(allow_abbrev=False)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--at", required=True)
    args = parser.parse_args()
    try:
        with args.snapshot.open("rb") as f:
            request = Request.model_validate_json(strict_json(f.read(MAX_BYTES + 1), max_bytes=MAX_BYTES))
        print(json.dumps(schedule(request, args.at), ensure_ascii=False))
    except (OSError, ValueError):
        parser.error("invalid snapshot or UTC time")


if __name__ == "__main__":
    main()
