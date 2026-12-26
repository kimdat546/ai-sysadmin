import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.api import create_app
from app.contracts import costs, full_report, load_context, policies
from app.mcp_adapter import MockStatusAdapter
from app.registry import import_snapshot, main

ROOT = Path(__file__).parents[1]
FIXTURE = ROOT / "fixtures/context.json"
NOW = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)
LATER = datetime(2025, 1, 3, tzinfo=timezone.utc)
TOKEN = secrets.token_urlsafe(32)
HEADERS = {"Authorization": "Bearer " + TOKEN}
MOCK = {"service": "infrastructure-mcp", "mode": "read_only", "execution_enabled": False,
        "development_builder": "demo", "credit_reserve_microusd": 0, "credit_balance_microusd": None}


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "registry.sqlite"
    import_snapshot(path, ROOT / "fixtures/resources.json", now=NOW)
    return path


@pytest.mark.parametrize("group,updates", [
    ("costs", {"billed_microunits": -1}), ("costs", {"accrued_microunits": True}),
    ("costs", {"accrued_microunits": "0"}), ("costs", {"currency": "usd"}),
    ("costs", {"period_end": "2024-01-01T00:00:00Z"}),
    ("costs", {"credit_expires_at": "2025-01-02T00:00:00"}),
    ("quotas", {"used": 0.1}), ("quotas", {"unit": ""}),
    ("permissions", {"access": "execute"}), ("permissions", {"execution_enabled": True}),
    ("permissions", {"observed_at": "2025-01-02T00:00:00Z"}),
])
def test_invalid_context(tmp_path, group, updates):
    raw = json.loads(FIXTURE.read_text())
    raw[group][0].update(updates)
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError):
        load_context(path, now=NOW)


def test_duplicate_and_size(tmp_path):
    raw = json.loads(FIXTURE.read_text())
    raw["quotas"] *= 2
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError):
        load_context(path, now=NOW)
    path.write_text('{"costs": [], "costs": []}')
    with pytest.raises(ValueError, match="duplicate JSON key"):
        load_context(path, now=NOW)
    path.write_bytes(b" " * 1_000_001)
    with pytest.raises(ValueError, match="too large"):
        load_context(path, now=NOW)


def test_unknown_zero_stale_and_no_authority(db):
    context = load_context(FIXTURE, now=NOW)
    result = full_report(db, context, now=NOW)
    financial = result["financial_observations"]
    assert result["billing"] is None and financial["billing_verified"] is False
    assert financial["costs"][0]["billed_microunits"] is None
    assert financial["costs"][0]["accrued_microunits"] == 0
    assert financial["quotas"][0]["included"] is None
    assert financial["quotas"][0]["used"] == 0
    assert financial["aggregate"] is None
    assert costs(context, now=LATER)["costs"][0]["freshness"] == "stale"
    assert policies(context, now=LATER)["permissions"][0]["freshness"] == "stale"
    assert result["policy"]["permissions_are_authorization"] is False
    assert result["policy"]["default_action"] == "deny"
    assert result["execution_enabled"] is False
    assert costs(load_context(None), now=NOW)["costs"] == []


def test_no_mixed_aggregation(tmp_path):
    raw = json.loads(FIXTURE.read_text())
    raw["costs"].append({**raw["costs"][0], "id": "demo-eur", "currency": "EUR"})
    raw["quotas"].append({**raw["quotas"][0], "id": "demo-bytes", "unit": "bytes"})
    path = tmp_path / "mixed.json"
    path.write_text(json.dumps(raw))
    result = costs(load_context(path, now=NOW), now=NOW)
    assert {r["currency"] for r in result["costs"]} == {"USD", "EUR"}
    assert {r["unit"] for r in result["quotas"]} == {"requests", "bytes"}
    assert result["aggregate"] is None


@pytest.mark.parametrize("route", ["/health", "/resources", "/resources/demo-host", "/capabilities", "/costs", "/policies", "/report"])
@pytest.mark.anyio
async def test_auth_all_routes(db, route, asgi_client):
    async with asgi_client(create_app(db, read_token=TOKEN, context_path=FIXTURE)) as client:
        assert (await client.get(route)).status_code == 401
        assert (await client.get(route, headers={"Authorization": "Bearer wrong"})).status_code == 401
        assert (await client.get(route, headers=[("Authorization", "Bearer " + TOKEN), ("Authorization", "Bearer wrong")])).status_code == 401
        assert (await client.get(route, headers=HEADERS)).status_code == 200


@pytest.mark.parametrize("token", ["", "short", "a" * 31 + " ", "é" * 32])
def test_bad_token(db, token):
    with pytest.raises(ValueError):
        create_app(db, read_token=token)


@pytest.mark.anyio
async def test_new_api_and_cli(db, capsys, asgi_client):
    before = db.read_bytes()
    async with asgi_client(create_app(db, read_token=TOKEN, context_path=FIXTURE), headers=HEADERS) as client:
        assert len((await client.get("/capabilities")).json()) == 2
        assert (await client.get("/costs")).json()["billing_verified"] is False
        assert (await client.get("/policies")).json()["execution_enabled"] is False
        assert (await client.get("/report")).json()["financial_observations"]["aggregate"] is None
        for route in ("/capabilities", "/costs", "/policies", "/report"):
            assert (await client.post(route, json={})).status_code == 405
    assert db.read_bytes() == before
    for command in ("capabilities", "costs", "policies", "report"):
        assert main(["--db", str(db), "--context", str(FIXTURE), command]) == 0
        assert json.loads(capsys.readouterr().out) is not None


@pytest.mark.parametrize("updates", [{"execution_enabled": True}, {"execution_enabled": 0},
    {"mode": "write"}, {"credit_balance_microusd": -1}, {"credit_balance_microusd": "0"},
    {"extra": "not-allowed"}])
def test_mcp_invalid(updates):
    with pytest.raises(ValueError):
        MockStatusAdapter(json.dumps({**MOCK, **updates}))


def test_mcp_allowlist():
    adapter = MockStatusAdapter(json.dumps(MOCK))
    result = adapter.call("get_system_status", {})
    assert result["credit_balance_microusd"] is None and result["authorization"] is False
    assert result["source"] == "mock" and result["execution_enabled"] is False
    for name, args in (("shell", {}), ("docker_discovery_summary", {}), ("get_system_status", {"execute": True}), ("get_system_status", [])):
        with pytest.raises(PermissionError):
            adapter.call(name, args)
    with pytest.raises(ValueError, match="duplicate JSON key"):
        MockStatusAdapter(json.dumps(MOCK)[:-1] + ',"execution_enabled":false}')


@pytest.mark.parametrize("group,key,value", [
    ("quotas", "unit", None), ("quotas", "used", False),
    ("costs", "currency", None), ("costs", "estimated_microunits", 2**63),
    ("costs", "period_start", "0"), ("costs", "period_end", "1738368000"),
    ("costs", "credit_expires_at", "0"), ("permissions", "observed_at", "0"),
])
def test_context_boundaries(tmp_path, group, key, value):
    data = json.loads(FIXTURE.read_text())
    data[group][0][key] = value
    path = tmp_path / "context.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_context(path, now=NOW)


def test_context_error_privacy(db, tmp_path, capsys):
    path = tmp_path / "context.json"
    path.write_text('{"costs":[{"id":"private@example.invalid"}]}')
    with pytest.raises(ValueError) as exc:
        create_app(db, read_token=TOKEN, context_path=path)
    assert "private@" not in str(exc.value)
    assert main(["--db", str(db), "--context", str(path), "report"]) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_snapshot_or_database"}


def test_report_provenance(db):
    result = full_report(db, load_context(FIXTURE, now=NOW), now=NOW)
    finance = result["financial_observations"]
    assert result["as_of"] == finance["as_of"] == result["policy"]["as_of"] == NOW.isoformat()
    for rows in (result["resources"], finance["costs"], finance["quotas"], result["policy"]["permissions"]):
        assert rows
        for row in rows:
            assert row["source"] == "fixture" and row["source_ref"].startswith("synthetic-")
            assert row["observed_at"] == "2025-01-01T00:00:00Z" and row["freshness"] == "fresh"


@pytest.mark.parametrize("field,value", [
    ("service", "other"), ("credit_reserve_microusd", True),
    ("credit_balance_microusd", 0.0), ("execution_enabled", None),
])
def test_mock_types(field, value):
    with pytest.raises(ValueError):
        MockStatusAdapter(json.dumps({**MOCK, field: value}))
