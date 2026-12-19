import json
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.api import create_app
from app.contracts import full_report, load_context
from app.mcp_adapter import MockStatusAdapter
from app.registry import import_snapshot, main, query_resources

ROOT = Path(__file__).parents[1]
NOW = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)
RESOURCES = ROOT / "fixtures/resources.json"
CONTEXT = ROOT / "fixtures/context.json"


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "registry.sqlite"
    import_snapshot(path, RESOURCES, now=NOW)
    return path


@pytest.mark.parametrize("raw", [
    b'{"x":' + b'[' * 1100 + b'0' + b']' * 1100 + b'}',
    b'{"x":' + b'[' * 20 + b'0' + b']' * 20 + b'}',
    b'{"x":NaN}', b'{"x":1e999}', b'{"x":' + b'9' * 100 + b'}',
    b'{"x":"\\ud800"}', b'{"\\ud800":0}', b'\xff', b'{',
    b'{"x":{"a":0,"a":1}}', '{"x":0}'.encode('utf-16'),
])
def test_malformed_boundaries(db, tmp_path, capsys, raw):
    path = tmp_path / "bad.json"
    path.write_bytes(raw)
    before = db.read_bytes()
    with pytest.raises(ValueError):
        import_snapshot(db, path, now=NOW)
    with pytest.raises(ValueError):
        load_context(path, now=NOW)
    with pytest.raises(ValueError):
        MockStatusAdapter(raw.decode("utf-8", errors="replace"))
    assert main(["--db", str(db), "import", str(path)]) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "invalid_snapshot_or_database"
    assert main(["--db", str(db), "--context", str(path), "report"]) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "invalid_snapshot_or_database"
    assert db.read_bytes() == before


@pytest.mark.parametrize("kind", ["duplicate", "oversized", "blob"])
@pytest.mark.anyio
async def test_existing_payload_rejected_on_read_and_import(db, kind, asgi_client):
    with closing(sqlite3.connect(db)) as conn, conn:
        raw = conn.execute("SELECT payload FROM resources WHERE id='demo-host'").fetchone()[0]
        bad = {"duplicate": raw[:-1] + ',"status":"online"}',
               "oversized": raw + " " * 4096, "blob": raw.encode()}[kind]
        conn.execute("UPDATE resources SET payload=? WHERE id='demo-host'", (bad,))
    before = db.read_bytes()
    with pytest.raises(ValueError):
        query_resources(db, now=NOW)
    with pytest.raises(ValueError):
        import_snapshot(db, RESOURCES, now=NOW)
    token = secrets.token_urlsafe(32)
    async with asgi_client(create_app(db, read_token=token), headers={"Authorization": "Bearer " + token}) as client:
        assert (await client.get("/report")).status_code == 503
    assert db.read_bytes() == before


def test_sqlite_backup_restore_drill(db, tmp_path):
    backup = tmp_path / "backup.sqlite"
    restored = tmp_path / "restored.sqlite"
    context_copy = tmp_path / "context.json"
    context_copy.write_bytes(CONTEXT.read_bytes())
    expected = full_report(db, load_context(CONTEXT, now=NOW), now=NOW)
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as src, closing(sqlite3.connect(backup)) as dst:
        src.backup(dst)
        assert dst.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    raw = json.loads(RESOURCES.read_text())
    raw["resources"][0].update(status="offline", observed_at="2025-01-01T01:00:00Z")
    changed = tmp_path / "changed.json"
    changed.write_text(json.dumps(raw))
    import_snapshot(db, changed, now=NOW)
    assert query_resources(db, "demo-host", now=NOW)[0]["status"] == "offline"
    with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as src, closing(sqlite3.connect(restored)) as dst:
        src.backup(dst)
        assert dst.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert dst.execute("PRAGMA user_version").fetchone() == (1,)
    assert full_report(restored, load_context(context_copy, now=NOW), now=NOW) == expected
    assert import_snapshot(restored, RESOURCES, now=NOW)["unchanged"] == 2
    assert query_resources(db, "demo-host", now=NOW)[0]["status"] == "offline"


@pytest.mark.parametrize("version", [0, 1, 2])
def test_foreign_schema(tmp_path, version):
    path = tmp_path / "foreign.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE VIEW unrelated AS SELECT 1")
        if version:
            conn.execute("CREATE TABLE resources (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        conn.execute(f"PRAGMA user_version={version}")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        import_snapshot(path, RESOURCES, now=NOW)
    with pytest.raises(ValueError):
        query_resources(path)
    assert path.read_bytes() == before


def test_partial_batch_rollback(db, tmp_path):
    data = json.loads(RESOURCES.read_text())
    data["resources"][0]["id"] = "demo-new"
    data["resources"][1]["status"] = "online"
    path = tmp_path / "batch.json"
    path.write_text(json.dumps(data))
    before = db.read_bytes()
    with pytest.raises(ValueError, match="conflicting"):
        import_snapshot(db, path, now=NOW)
    assert db.read_bytes() == before
