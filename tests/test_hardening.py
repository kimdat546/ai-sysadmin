import json
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.api import create_app
from app.contracts import costs, full_report, load_context
from app.registry import import_snapshot, main, query_resources

ROOT = Path(__file__).parents[1]
NOW = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "registry.sqlite"
    import_snapshot(path, ROOT / "fixtures/resources.json", now=NOW)
    return path


def write(path, value):
    path.write_text(json.dumps(value))
    return path


def test_accumulated_limit_and_atomic_rollback(db, tmp_path):
    base = json.loads((ROOT / "fixtures/resources.json").read_text())["resources"][0]
    path = write(tmp_path / "batch.json", {"resources": [{**base, "id": f"demo-{i}"} for i in range(998)]})
    assert import_snapshot(db, path, now=NOW)["inserted"] == 998
    assert len(query_resources(db, now=NOW)) == 1000
    assert import_snapshot(db, path, now=NOW)["unchanged"] == 998
    changed = {**base, "observed_at": "2025-01-01T01:00:00Z", "status": "offline"}
    overflow = write(tmp_path / "overflow.json", {"resources": [changed, {**base, "id": "overflow"}]})
    with pytest.raises(ValueError, match="resource limit"):
        import_snapshot(db, overflow, now=NOW)
    assert query_resources(db, "demo-host", now=NOW)[0]["status"] == "online"
    assert not query_resources(db, "overflow", now=NOW)
    assert import_snapshot(db, write(overflow, {"resources": [changed]}), now=NOW)["updated"] == 1


@pytest.mark.parametrize("corruption", ["oversize", "wrong-id", "too-many"])
@pytest.mark.anyio
async def test_reject_invalid_database(db, corruption, asgi_client):
    with closing(sqlite3.connect(db)) as conn, conn:
        payload = conn.execute("SELECT payload FROM resources WHERE id='demo-host'").fetchone()[0]
        if corruption == "oversize":
            conn.execute("UPDATE resources SET payload=? WHERE id='demo-host'", (payload + " " * 4096,))
        elif corruption == "wrong-id":
            conn.execute("UPDATE resources SET id='wrong-id' WHERE id='demo-host'")
        else:
            conn.executemany("INSERT INTO resources VALUES (?, ?)", [(f"bad-{i}", payload) for i in range(999)])
    with pytest.raises(ValueError):
        query_resources(db, now=NOW)
    token = secrets.token_urlsafe(32)
    async with asgi_client(create_app(db, read_token=token), headers={"Authorization": "Bearer " + token}) as client:
        assert (await client.get("/resources")).status_code == 503


@pytest.mark.parametrize("group,field,value", [
    ("permissions", "resource_id", "missing"),
    ("costs", "provider", "missing"),
    ("quotas", "provider", "demo-host"),
])
@pytest.mark.anyio
async def test_references_fail_closed(db, tmp_path, capsys, group, field, value, asgi_client):
    raw = json.loads((ROOT / "fixtures/context.json").read_text())
    raw[group][0][field] = value
    path = write(tmp_path / "context.json", raw)
    with pytest.raises(ValueError):
        full_report(db, load_context(path, now=NOW), now=NOW)
    token = secrets.token_urlsafe(32)
    before = db.read_bytes()
    async with asgi_client(create_app(db, read_token=token, context_path=path), headers={"Authorization": "Bearer " + token}) as client:
        for route in ("costs", "policies", "report"):
            response = await client.get("/" + route)
            assert response.status_code == 503
            assert response.json() == {"detail": "registry unavailable"}
    for command in ("costs", "policies", "report"):
        assert main(["--db", str(db), "--context", str(path), command]) == 2
        assert json.loads(capsys.readouterr().out)["error"] == "invalid_snapshot_or_database"
    assert db.read_bytes() == before


@pytest.mark.anyio
async def test_reference_rechecked_after_import(db, tmp_path, asgi_client):
    token = secrets.token_urlsafe(32)
    raw = json.loads((ROOT / "fixtures/resources.json").read_text())
    raw["resources"][1].update(type="host", observed_at="2025-01-01T01:00:00Z")
    async with asgi_client(create_app(db, read_token=token, context_path=ROOT / "fixtures/context.json"), headers={"Authorization": "Bearer " + token}) as client:
        assert (await client.get("/costs")).status_code == 200
        import_snapshot(db, write(tmp_path / "changed.json", raw), now=NOW)
        assert (await client.get("/costs")).status_code == 503


@pytest.mark.parametrize("instant,period,expiry", [
    ("2024-12-31T23:59:59+00:00", "upcoming", "not_expired"),
    ("2025-01-01T00:00:00+00:00", "active", "not_expired"),
    ("2025-01-15T00:00:00+00:00", "active", "expired"),
    ("2025-02-01T00:00:00+00:00", "ended", "expired"),
])
def test_period_expiry_boundaries(tmp_path, instant, period, expiry):
    raw = json.loads((ROOT / "fixtures/context.json").read_text())
    raw["costs"][0].update(credit_microunits=123, credit_expires_at="2025-01-15T00:00:00Z")
    context = load_context(write(tmp_path / "credit.json", raw), now=NOW)
    result = costs(context, now=datetime.fromisoformat(instant))
    assert result["costs"][0]["period_status"] == period
    assert result["quotas"][0]["period_status"] == period
    assert result["costs"][0]["credit_expiry_status"] == expiry
    assert result["costs"][0]["credit_microunits"] == 123
    assert result["billing_verified"] is False and result["aggregate"] is None


def test_unknown_credit_preserved(db):
    result = full_report(db, load_context(ROOT / "fixtures/context.json", now=NOW), now=NOW)
    cost = result["financial_observations"]["costs"][0]
    assert cost["credit_expiry_status"] == "unknown" and cost["credit_microunits"] is None
    assert result["policy"]["default_action"] == "deny"
    assert result["execution_enabled"] is False
