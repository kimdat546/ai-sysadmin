import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.api import create_app
from app.registry import import_snapshot, main, query_resources, report

TOKEN = secrets.token_urlsafe(32)
HEADERS = {"Authorization": "Bearer " + TOKEN}
FIXTURE = Path(__file__).parents[1] / "fixtures/resources.json"
NOW = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "registry.sqlite"
    import_snapshot(path, FIXTURE, now=NOW)
    return path


def changed(tmp_path, **updates):
    data = json.loads(FIXTURE.read_text())
    data["resources"][0].update(updates)
    path = tmp_path / "changed.json"
    path.write_text(json.dumps(data))
    return path


def test_idempotent(db):
    assert import_snapshot(db, FIXTURE, now=NOW) == {"inserted": 0, "updated": 0, "unchanged": 2}
    assert len(query_resources(db, now=NOW)) == 2


@pytest.mark.parametrize("updates", [
    {"ram_available_mib": -1}, {"cpu_threads": "4"}, {"cpu_threads": True},
    {"ram_available_mib": 4097}, {"secret": "not-allowed"},
    {"observed_at": "2025-01-01T00:00:00"}, {"observed_at": "2025-01-02T00:00:00Z"},
    {"id": "demo-provider"}, {"capabilities": ["cpu", "cpu"]},
])
def test_reject_invalid(db, tmp_path, updates):
    before = query_resources(db, now=NOW)
    with pytest.raises(ValueError):
        import_snapshot(db, changed(tmp_path, **updates), now=NOW)
    assert query_resources(db, now=NOW) == before


def test_update_and_conflict(db, tmp_path):
    assert import_snapshot(db, changed(tmp_path, observed_at="2025-01-01T01:00:00Z", ram_available_mib=0), now=NOW)["updated"] == 1
    with pytest.raises(ValueError):
        import_snapshot(db, FIXTURE, now=NOW)
    assert query_resources(db, "demo-host", now=NOW)[0]["ram_available_mib"] == 0


def test_atomic_conflict(db, tmp_path):
    data = json.loads(FIXTURE.read_text())
    data["resources"][0]["observed_at"] = "2025-01-01T01:00:00Z"
    data["resources"][1]["status"] = "online"
    path = tmp_path / "conflict.json"
    path.write_text(json.dumps(data))
    before = query_resources(db, now=NOW)
    with pytest.raises(ValueError):
        import_snapshot(db, path, now=NOW)
    assert query_resources(db, now=NOW) == before


def test_unknown_and_stale(db):
    assert query_resources(db, "demo-host", now=NOW)[0]["effective_status"] == "online"
    stale = query_resources(db, "demo-host", now=datetime(2025, 1, 3, tzinfo=timezone.utc))[0]
    assert stale["freshness"] == "stale" and stale["effective_status"] == "unknown"
    assert query_resources(db, "demo-provider", now=NOW)[0]["ram_available_mib"] is None
    assert report(db, now=NOW)["billing"] is None
    assert report(db, now=NOW)["execution_enabled"] is False


@pytest.mark.anyio
async def test_read_does_not_create(tmp_path, asgi_client):
    missing = tmp_path / "missing.sqlite"
    async with asgi_client(create_app(missing, read_token=TOKEN), headers=HEADERS) as client:
        assert (await client.get("/health")).status_code == 503
    assert not missing.exists()


@pytest.mark.anyio
async def test_api_read_only(db, asgi_client):
    before = db.read_bytes()
    async with asgi_client(create_app(db, read_token=TOKEN), headers=HEADERS) as client:
        assert (await client.get("/health")).json()["status"] == "ok"
        assert len((await client.get("/resources")).json()) == 2
        assert (await client.get("/resources/demo-host")).status_code == 200
        assert (await client.get("/resources/missing")).status_code == 404
        assert (await client.get("/report")).json()["billing"] is None
        assert (await client.post("/resources", json={})).status_code == 405
        assert (await client.delete("/resources/demo-host")).status_code == 405
    assert db.read_bytes() == before


def test_cli(db, capsys):
    assert main(["--db", str(db), "health"]) == 0
    assert json.loads(capsys.readouterr().out)["execution_enabled"] is False
    assert main(["--db", str(db), "get", "missing"]) == 1
    assert json.loads(capsys.readouterr().out)["error"] == "not_found"


def test_duplicate_key(db, tmp_path):
    path = tmp_path / "duplicate.json"
    path.write_text('{"resources": [], "resources": []}')
    with pytest.raises(ValueError, match="duplicate JSON key"):
        import_snapshot(db, path, now=NOW)


@pytest.mark.parametrize("stamp", ["0", "2025-01-01T00:00:00.0000009Z", "2025-01-01T00:00:00-00:00"])
def test_ambiguous_timestamp(tmp_path, stamp):
    with pytest.raises(ValueError):
        import_snapshot(tmp_path / "new.sqlite", changed(tmp_path, observed_at=stamp), now=NOW)


def test_private_argument(capsys):
    with pytest.raises(SystemExit) as error:
        main(["--db", "unused", "private@example.invalid"])
    assert error.value.code == 2
    assert "private@" not in capsys.readouterr().err


@pytest.mark.anyio
async def test_read_surface(db, asgi_client, capsys):
    before = db.read_bytes()
    api = create_app(db, read_token=TOKEN)
    assert len(api.routes) == 7
    assert all(route.methods == {"GET"} for route in api.routes)
    async with asgi_client(api, headers=HEADERS) as client:
        for path in ("/health", "/resources", "/resources/demo-host", "/capabilities",
                     "/costs", "/policies", "/report"):
            for method in ("POST", "PUT", "PATCH", "DELETE"):
                assert (await client.request(method, path)).status_code == 405
            command = ["get", "demo-host"] if path.endswith("demo-host") else [
                "list" if path == "/resources" else path[1:]]
            assert main(["--db", str(db), *command]) == 0
            json.loads(capsys.readouterr().out)
    assert db.read_bytes() == before


def test_missing_is_not_null(db, tmp_path):
    data = json.loads(FIXTURE.read_text())
    del data["resources"][1]["ram_available_mib"]
    path = tmp_path / "missing.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="ram_available_mib"):
        import_snapshot(db, path, now=NOW)
    assert query_resources(db, "demo-provider", now=NOW)[0]["ram_available_mib"] is None


def test_microsecond_roundtrip(db, tmp_path):
    path = changed(tmp_path, observed_at="2025-01-01T00:00:00.000001+00:00")
    assert import_snapshot(db, path, now=NOW)["updated"] == 1
    assert import_snapshot(db, path, now=NOW)["unchanged"] == 2
    assert query_resources(db, "demo-host", now=NOW)[0]["observed_at"] == "2025-01-01T00:00:00.000001Z"
