"""Rehearse a quiescent offline checkpoint. Only synthetic state under .local."""
import json
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest

from app import advisor, drill, retrieval
from app.api import create_app

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ("resources", "context", "placement", "dashboard", "monitor", "capacity-limits",
            "capacity-finance", "machines", "runbooks.vi")
DATABASES = ("registry.sqlite", "decisions.sqlite", "drill.sqlite")
JOB = ("--ram-decimal-gb", "4", "--minutes", "30")
SOURCES = ("--fixture", "fixtures/dashboard.json", "--evidence", "fixtures/capacity-limits.json",
           "--finance", "fixtures/capacity-finance.json")
CAPACITY = (*SOURCES, *JOB)
NOW = "2026-12-20T06:00:00Z"
HISTORY = ("--history", "decisions.sqlite")


@pytest.fixture
def workspace():
    local = ROOT / ".local"
    assert not local.is_symlink()
    local.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=local) as name:
        yield Path(name)


def cli(root, module, *args):
    process = subprocess.run([sys.executable, "-E", "-B", "-W", "error", "-m", "app." + module, *args],
                             cwd=root, timeout=10, text=True, capture_output=True, check=True)
    assert not process.stderr
    return process.stdout if module == "monitor" else json.loads(process.stdout)


def copy_state(source, target, files):
    target.mkdir()
    for name in files:
        path = target / name
        path.parent.mkdir(exist_ok=True)
        shutil.copyfile(source / name, path)
    for name in DATABASES:
        with closing(sqlite3.connect((source / name).as_uri() + "?mode=ro", uri=True)) as original, \
                closing(sqlite3.connect(target / name)) as replica:
            original.backup(replica)
            assert replica.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


def manifest(root, files):
    return {name: sha256((root / name).read_bytes()).hexdigest() for name in files}


def verify(root, expected):
    if manifest(root, expected) != expected:
        raise ValueError("checkpoint mismatch")


def inspect_cli(root):
    report = cli(root, "registry", "--db", "registry.sqlite", "--context", "fixtures/context.json", "report")
    for section in (report, report["financial_observations"], report["policy"]):
        section.pop("as_of")
    assert report["count"] == 2 and report["policy"]["default_action"] == "deny"
    history = cli(root, "advisor", "--show-history", *HISTORY, "--json")
    assert [row["decision"] for row in history] == ["recommend", "recommend", "queue"]
    fresh = cli(root, "capacity", *CAPACITY, "--now", NOW)
    expired = cli(root, "capacity", *CAPACITY, "--now", "2026-12-20T06:15:00Z")
    assert fresh["selected"] == "lab" and expired["decision"] == "queue"
    monitor = cli(root, "monitor", "fixtures/monitor.json", "--now", "2026-12-19T06:00:00Z")
    assert "4096/8192 MiB" in monitor and "còn lại 30" in monitor
    quote = cli(root, "consult", "Bàn giao ca", "--now", NOW)
    assert quote["id"] == "hd-01"
    advice = cli(root, "consult", "4 GB RAM trong 30 phút, chạy ở đâu?", *SOURCES, "--now", NOW)
    assert advice["kind"] == "rules" and advice["selected"] == fresh["selected"]
    return report, history, fresh, expired, monitor, quote, advice


async def inspect_api(root, asgi_client):
    token = secrets.token_urlsafe(32)
    api = create_app(root / DATABASES[0], context_path=root / "fixtures/context.json", read_token=token)
    async with asgi_client(api) as client:
        assert (await client.get("/report")).status_code == 401
        client.headers["Authorization"] = "Bearer " + token
        for endpoint in ("health", "resources", "resources/demo-host", "costs", "capabilities", "policies"):
            assert (await client.get("/" + endpoint)).status_code == 200
        response = await client.get("/report")
        assert response.status_code == 200
        data = response.json()
        for section in (data, data["financial_observations"], data["policy"]):
            section.pop("as_of")
        return data


def simulate(db, root, key, *, timeout=False):
    request = drill.Request.model_validate_json((root / "fixtures/placement.json").read_bytes())
    task = drill.Task(key=key, action="quote-handover", placement=request, target="demo-a",
                      routes=(drill.OFFERS["local-quote"],))
    start = datetime.fromisoformat("2026-12-20T05:01:00Z")
    approval = drill.MockApproval(scope=task.scope(), issued=start, expires=start + timedelta(minutes=1),
                                  limit_microusd=0)
    clock = iter([start, start + timedelta(seconds=5 if timeout else 0)])
    return drill.execute(db, task, approval, lambda: next(clock))["outcome"]


@pytest.mark.anyio
async def test_restore_application(workspace, asgi_client, monkeypatch):
    source, backup, restored = [workspace / name for name in ("source", "backup", "restored")]
    files = [path.relative_to(ROOT) for path in (ROOT / "app").glob("*.py")]
    files.extend(Path("fixtures") / (name + ".json") for name in FIXTURES)
    for name in files:
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, source / name)
    registry = ("--db", "registry.sqlite", "import", "fixtures/resources.json")
    assert cli(source, "registry", *registry)["inserted"] == 2
    cli(source, "advisor", "--json", "--machines", "fixtures/machines.json", *JOB,
        "--now", "2026-12-19T06:00:00Z", *HISTORY)
    for stamp in (NOW, "2026-12-20T06:15:00Z"):
        cli(source, "capacity", *CAPACITY, "--now", stamp, *HISTORY)
    monkeypatch.setattr(retrieval, "FIXTURES", source / "fixtures")
    with closing(sqlite3.connect(source / DATABASES[2])) as db:
        drill.initialize(db)
        assert simulate(db, source, "one") == "recorded"
        assert simulate(db, source, "two", timeout=True) == "timeout"
    expected = inspect_cli(source)
    assert await inspect_api(source, asgi_client) == expected[0]

    # All writers closed. Hash the backup, since SQLite backup may change header bytes.
    copy_state(source, backup, files)
    sealed = manifest(backup, [*files, *DATABASES])
    source.rename(workspace / "unavailable")
    verify(backup, sealed)
    copy_state(backup, restored, files)
    verify(restored, {name: sealed[name] for name in files})
    assert inspect_cli(restored) == expected
    assert await inspect_api(restored, asgi_client) == expected[0]
    assert cli(restored, "registry", *registry)["unchanged"] == 2
    monkeypatch.setattr(retrieval, "FIXTURES", restored / "fixtures")
    with closing(sqlite3.connect(restored / DATABASES[2])) as db:
        assert db.execute("SELECT outcome FROM audit ORDER BY rowid").fetchall() == [
            ("recorded",), ("timeout",)]
        assert simulate(db, restored, "one") == "duplicate"
        assert simulate(db, restored, "two") == "recorded"
        assert simulate(db, restored, "three") == "no_route"
        assert db.execute("SELECT count(*), sum(cost) FROM receipts").fetchone() == (2, 0)
    verify(backup, sealed)
    # Valid JSON with different semantics must still fail the copy check.
    (backup / "fixtures/context.json").write_text("{}")
    with pytest.raises(ValueError, match="checkpoint mismatch"):
        verify(backup, sealed)


def test_retention_only_in_disposable_history(workspace):
    # Synthetic cutoff for this rehearsal only. Replay timestamps are not insertion times.
    path = workspace / DATABASES[1]
    for stamp in ("06:15:00", "06:00:00", "06:14:59.999999"):
        cli(ROOT, "capacity", *CAPACITY, "--now", f"2026-12-20T{stamp}Z", "--history", str(path))
    rows = advisor.read_history(path)
    cutoff = datetime.fromisoformat("2026-12-20T06:14:59.999999Z")
    expired = [(row["id"],) for row in rows if datetime.fromisoformat(row["as_of"]) <= cutoff]
    assert expired == [(2,), (3,)]
    with closing(sqlite3.connect(path)) as db:
        advisor.check_history(db)
        statement = "DELETE FROM decisions WHERE id=?"
        db.executemany(statement, expired)
        db.rollback()
        assert advisor.read_history(path) == rows
        with db:
            db.executemany(statement, expired)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert advisor.read_history(path) == rows[:1]
