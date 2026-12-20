"""Single-snapshot incident triage and placement. Simulation only."""
import argparse
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, TypeAdapter, model_validator

from app.advisor import Count, Job, Machine, Strict, recommend
from app.contracts import TELEMETRY_TTL, telemetry_freshness
from app.json_input import strict_json
from app.registry import MAX_BYTES, UtcTimestamp

RUNBOOK = {
    "future": ("unknown", "Đối chiếu đồng hồ và nguồn lấy mẫu."),
    "stale": ("unknown", "Thu mẫu mới trước khi kết luận."),
    "offline": ("critical", "Đối chiếu sự kiện mất kết nối và heartbeat."),
    "oom": ("critical", "Xem bộ đếm OOM và giới hạn RAM của nhóm."),
    "disk": ("warning", "Kiểm tra dung lượng trống và tốc độ tăng log."),
    "memory": ("warning", "Kiểm tra RAM dự phòng và swap."),
    "incomplete": ("unknown", "Bổ sung trạng thái và số đo còn thiếu."),
    "pressure": ("warning", "Kiểm tra áp lực bộ nhớ, nhiệt độ và giới hạn CPU."),
}


class Node(Machine):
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
        return self


def triage(node, now, *, dashboard=False):
    """Keep the previous call signature. All telemetry uses the Machines cutoff."""
    current = TypeAdapter(UtcTimestamp).validate_python(now)
    return _incidents(node, telemetry_freshness(current - node.observed_at))


def _incidents(node, freshness):
    codes = []
    if freshness == "unknown":
        codes.append("future")
    elif freshness == "stale":
        codes.append("stale")
    else:
        if node.status == "offline":
            codes.append("offline")
        if node.oom_last_15m:
            codes.append("oom")
        if node.disk_free_mib is not None and node.disk_free_mib < 1024:
            codes.append("disk")
        if node.ram_available_mib is not None and node.ram_available_mib < 512:
            codes.append("memory")
        if node.status == "unknown" or None in (
            node.free_cpu, node.oom_last_15m, node.ram_available_mib, node.disk_free_mib
        ):
            codes.append("incomplete")
    return [dict(code=c, severity=RUNBOOK[c][0], check=RUNBOOK[c][1]) for c in codes]


def schedule(request: Request, now, *, dashboard=False):
    now = TypeAdapter(UtcTimestamp).validate_python(now)
    result = recommend(request.nodes, request.job, now, telemetry=True)
    result["telemetry_ttl_seconds"] = int(TELEMETRY_TTL.total_seconds())
    for node, row in zip(request.nodes, result["candidates"], strict=True):
        row["incidents"] = _incidents(node, row["freshness"])
        row["evidence"] = node.model_dump(mode="json", exclude={"cost"})
        reasons = row["reasons"]
        if row["incidents"]:
            reasons.append("incident")
        if node.privacy == "unknown" or (request.privacy == "private" and node.privacy != "private"):
            reasons.append("privacy")
        if node.free_cpu is None or node.free_cpu < request.cpu:
            reasons.append("cpu")
        if node.disk_free_mib is None or node.disk_free_mib < request.disk_mib + 1024:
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
    parser = argparse.ArgumentParser()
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
