"""Executable proposal only. No tool registration, discovery or I/O beyond fixtures."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal

import pytest
from pydantic import Field, TypeAdapter

from app.contracts import Strict, TELEMETRY_TTL, view
from app.json_input import strict_json
from app.mcp_adapter import MockStatusAdapter
from app.monitor import Charge, latest

NOW = datetime.fromisoformat("2026-12-19T06:00:00Z")
MACHINE = "proposed_machine"
COST = "proposed_cost"
Safe = Annotated[int, Field(ge=0, le=2**53 - 1)]


class Memory(Strict):
    version: int = Field(alias="schema", ge=1, le=1)
    node: Literal["demo-a"]
    observed: int = Field(ge=1700000000, le=int(NOW.timestamp()))
    memory_bytes: tuple[Safe, Safe] | None


class MemoryV2(Memory):
    version: int = Field(alias="schema", ge=2, le=2)
    swap_bytes: tuple[Safe, Safe] | None


class Snapshot(Strict):
    source: Literal["fixture"]
    source_ref: Literal["demo-telemetry", "demo-ledger"]
    complete: bool
    rows: tuple[dict, ...] = Field(min_length=1, max_length=1000)


def machine(rows):
    samples = TypeAdapter(tuple[MemoryV2 | Memory, ...]).validate_json(json.dumps(rows))
    if len(set(samples)) != 1:
        return None
    sample = samples[0]
    observed = datetime.fromtimestamp(sample.observed, timezone.utc)
    if NOW - observed >= TELEMETRY_TTL or sample.memory_bytes is None:
        return None
    total, available = sample.memory_bytes
    swap = getattr(sample, "swap_bytes", None)
    if not total or available > total or (swap and swap[0] > swap[1]):
        return None
    return observed, available, swap


def cost(rows):
    charges = TypeAdapter(tuple[Charge, ...]).validate_json(json.dumps(rows))
    selected = latest(charges, NOW)
    if len(selected) != 1:
        return None
    row = next(iter(selected.values()))
    info = view(row, NOW)
    if (row.source_ref != "demo-ledger" or row.charge_ref != "line-compute"
            or row.provider != "demo-provider" or row.project != "demo"
            or row.currency != "USD" or row.category != "variable"
            or info["period_status"] != "active" or info["freshness"] != "fresh"
            or row.billed_microunits is None):
        return None
    return row.observed_at, row.billed_microunits


def simulate(results, name):
    """Map a fixture tool name to its MCP result. None means unknown."""
    result = results.get(name)
    if (not isinstance(result, dict) or set(result) != {"isError", "content"}
            or result["isError"] is not False):
        return None
    content = result.get("content")
    if not isinstance(content, list) or len(content) != 1:
        return None
    block = content[0]
    if not isinstance(block, dict) or set(block) != {"type", "text"} or block["type"] != "text":
        return None
    try:
        data = Snapshot.model_validate_json(strict_json(block.get("text"), max_bytes=65536))
        if data.complete:
            if name == MACHINE and data.source_ref == "demo-telemetry":
                return machine(data.rows)
            if name == COST and data.source_ref == "demo-ledger":
                return cost(data.rows)
    except ValueError:
        return None
    return None


@pytest.fixture(params=[MACHINE, COST])
def tool(request):
    return request.param


@pytest.fixture
def payload():
    return json.loads(Path("fixtures/mcp-proposal.json").read_bytes())


def result(data):
    return {"isError": False, "content": [{"type": "text", "text": json.dumps(data)}]}


@pytest.mark.parametrize("failure", [None, {"error": {"code": -32601}}, {"error": "denied"},
                                      {"isError": False, "content": []}])
def test_unavailable(tool, failure):
    assert simulate({} if failure is None else {tool: failure}, tool) is None


def test_proposal_never_authorized(tool, payload):
    status = MockStatusAdapter(json.dumps(dict(
        service="infrastructure-mcp", mode="read_only", execution_enabled=False,
        development_builder="demo", credit_reserve_microusd=0, credit_balance_microusd=None)))
    with pytest.raises(PermissionError):
        status.call(tool, {})
    response = result(payload[tool])
    assert simulate({tool: response | {"error": "denied"}}, tool) is None
    response["isError"] = True
    assert simulate({tool: response}, tool) is None


@pytest.mark.parametrize("change", [{"complete": False}, {"rows": []}, {"source": "live"},
                                     {"source_ref": "other"}, {"complete": 1}])
def test_incomplete(tool, payload, change):
    assert simulate({tool: result(payload[tool] | change)}, tool) is None


def test_replay_and_conflict(tool, payload):
    data = payload[tool]
    expected = (NOW - timedelta(seconds=899), 4096, None) if tool == MACHINE else (NOW, 0)
    data["rows"].append(data["rows"][0].copy())
    assert simulate({tool: result(data)}, tool) == expected
    key = "memory_bytes" if tool == MACHINE else "billed_microunits"
    data["rows"][1][key] = None
    assert simulate({tool: result(data)}, tool) is None


@pytest.mark.parametrize("name,change", [
    (MACHINE, {"schema": True}), (MACHINE, {"schema": 2}), (MACHINE, {"schema": 3}),
    (MACHINE, {"node": "other"}), (MACHINE, {"observed": 1797659099}), (MACHINE, {"observed": 1797659100}),
    (MACHINE, {"observed": 1797660001}), (MACHINE, {"memory_bytes": None}),
    (MACHINE, {"memory_bytes": [3, 4]}), (MACHINE, {"swap_bytes": None}),
    (MACHINE, {"schema": 2, "swap_bytes": [4, 3]}),
    (COST, {"observed_at": "2026-12-18T05:59:59Z"}),
    (COST, {"observed_at": "2026-12-19T06:00:01Z"}),
    (COST, {"period_end": NOW.isoformat()}), (COST, {"billed_microunits": None}),
    (COST, {"kind": "summary"}), (COST, {"source_ref": "other"}), (COST, {"project": None}), (COST, {"currency": "EUR"}),
])
def test_unknown(payload, name, change):
    data = payload[name]
    data["rows"][0].update(change)
    assert simulate({name: result(data)}, name) is None


@pytest.mark.parametrize("swap", [None, [0, 0], [2, 8]])
def test_schema_two(payload, swap):
    data = payload[MACHINE]
    data["rows"][0].update(schema=2, swap_bytes=swap, memory_bytes=[8192, 0])
    assert simulate({MACHINE: result(data)}, MACHINE) == (NOW - timedelta(seconds=899), 0, swap and tuple(swap))
