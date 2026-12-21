"""Rehearse a quiescent offline checkpoint. Only synthetic state under .local."""
import asyncio
import json
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from app import advisor, drill, gateway, retrieval
from app.api import create_app

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ("resources", "context", "placement", "dashboard", "monitor", "capacity-limits",
            "capacity-finance", "machines", "runbooks.vi")
GATEWAY = "gateway.sqlite"
DATABASES = ("registry.sqlite", "decisions.sqlite", "drill.sqlite", GATEWAY)
START = datetime.fromisoformat("2026-12-20T05:01:00Z")
REGISTRY = ("--db", "registry.sqlite", "import", "fixtures/resources.json")
JOB = ("--ram-decimal-gb", "4", "--minutes", "30")
SOURCES = ("--fixture", "fixtures/dashboard.json", "--evidence", "fixtures/capacity-limits.json",
           "--finance", "fixtures/capacity-finance.json")
CAPACITY = (*SOURCES, *JOB)
NOW = "2026-12-20T06:00:00Z"
HISTORY = ("--history", "decisions.sqlite")


@pytest.fixture(scope="module")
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


def reader(path):
    if path.name == GATEWAY:
        return gateway.open_restore(path)
    return closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True))


def copy_state(source, target, files):
    # All writers closed. Hash the backup, since SQLite backup can change header bytes.
    target.mkdir()
    for name in files:
        path = target / name
        path.parent.mkdir(exist_ok=True)
        shutil.copyfile(source / name, path)
    for name in DATABASES:
        with reader(source / name) as original, closing(sqlite3.connect(target / name)) as replica:
            original.backup(replica)
            assert replica.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    return manifest(target, [*files, *DATABASES])


def manifest(root, files):
    return {name: sha256((root / name).read_bytes()).hexdigest() for name in files}


def verify(root, expected):
    # The reference stays outside the backup. Reject unsealed WALs and extra code too.
    entries = list(root.rglob("*"))
    names = {p.relative_to(root) for p in entries if p.is_file()}
    if (root.is_symlink() or any(p.is_symlink() or not (p.is_dir() or p.is_file()) for p in entries)
            or not set(map(Path, DATABASES)) <= names
            or names != set(map(Path, expected)) or manifest(root, expected) != expected):
        raise ValueError("checkpoint mismatch")


def restore(backup, target, expected):
    verify(backup, expected)
    # The sealed DBs are standalone files. Preserve their exact bytes in a fresh tree.
    shutil.copytree(backup, target)
    verify(target, expected)
    for name in DATABASES:
        with reader(target / name) as db:
            assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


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


async def inspect_api(root):
    token = secrets.token_urlsafe(32)
    api = create_app(root / DATABASES[0], context_path=root / "fixtures/context.json", read_token=token)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api),
                                 base_url="http://test.invalid", trust_env=False) as client:
        assert (await client.get("/report")).status_code == 401
        client.headers["Authorization"] = "Bearer " + token
        health = await client.get("/health")
        assert health.status_code == 200 and health.json()["execution_enabled"] is False
        for endpoint in ("resources", "resources/demo-host", "costs", "capabilities", "policies"):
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
    approval = drill.MockApproval(scope=task.scope(), issued=START, expires=START + timedelta(minutes=1),
                                  limit_microusd=0)
    clock = iter([START, START + timedelta(seconds=5 if timeout else 0)])
    return drill.execute(db, task, approval, lambda: next(clock))["outcome"]


def submit(db, root, key, provider, adapter):
    placement = drill.Request.model_validate_json((root / "fixtures/placement.json").read_bytes())
    job = drill.Task(key=key, action="quote-handover", target="demo-a",
                     placement=placement.model_copy(update={"privacy": "public"}),
                     routes=(drill.OFFERS[provider],))
    approval = drill.MockApproval(scope=job.scope(), issued=START, expires=START + timedelta(minutes=1),
                                  limit_microusd=3)
    return gateway.execute(db, job, approval, lambda: START, adapter=adapter)


def inspect_application():
    """Run in a fresh interpreter with only the chosen application's tree on the import path."""
    root = Path.cwd()
    assert retrieval.FIXTURES == root / "fixtures"
    for name, module in tuple(sys.modules.items()):
        if name == "app" or name.startswith("app."):
            assert Path(module.__file__).resolve().is_relative_to(root / "app")
    report = asyncio.run(inspect_api(root))
    with reader(root / "drill.sqlite") as db:
        assert drill.ledger_usage(db) == (0, {"local-quote": 1})
        audit = db.execute("SELECT id, outcome FROM audit ORDER BY rowid").fetchall()
    with gateway.open_restore(root / GATEWAY) as db:
        rows = db.execute("SELECT * FROM attempts ORDER BY request, provider").fetchall()
        pending = gateway.pending(db)
        balance = gateway.statement(db, START)
        adapter = Mock(return_value=gateway.Result.USED)
        for key, provider in (("paid", "fixture-api"), ("new", "local-quote")):
            with pytest.raises(PermissionError, match="restore"):
                submit(db, root, key, provider, adapter)
        for state, attempt in pending:
            with pytest.raises(PermissionError, match="restore"):
                if state == "unknown":
                    gateway.reconcile(db, attempt, gateway.Result.UNUSED)
                else:
                    gateway.recover(db, gateway.FixtureReceipt(
                        source="fixture", **vars(attempt), used_calls=0, charged_microusd=0))
        adapter.assert_not_called()
        assert db.total_changes == 0 and gateway.pending(db) == pending
        assert gateway.statement(db, START) == balance
    # Counts are observations of this snapshot only, never a spendable allowance.
    return dict(report=report, audit=audit, rows=rows,
                pending=[(state, vars(attempt)) for state, attempt in pending],
                balance=balance)


def probe(root):
    # Load the trusted test driver by path, without adding its parent project to sys.path.
    code = """
import json, runpy, sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
print(json.dumps(runpy.run_path(sys.argv[1])["inspect_application"]()))
"""
    result = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(Path(__file__).resolve())],
                            cwd=root, capture_output=True, text=True, timeout=12, check=True)
    return json.loads(result.stdout)


# Fixed public fixture tables, including the history allocation counter.
TABLES = (("resources",), ("decisions", "sqlite_sequence"), ("receipts", "audit"),
          ("periods", "attempts"))


def transaction_rows(root):
    rows = []
    for name, tables in zip(DATABASES, TABLES, strict=True):
        with reader(root / name) as db:
            db.execute("BEGIN")
            assert set(db.execute("SELECT name FROM sqlite_schema WHERE type='table'")) == {
                (table,) for table in tables}
            for table in tables:
                rows.append(tuple(db.execute(f"SELECT rowid, * FROM {table} ORDER BY rowid")))
            assert db.total_changes == 0
    return tuple(rows)


@dataclass(frozen=True)
class Reference:
    early: tuple
    latest: tuple


def compare_checkpoint(root, reference):
    """Only compare with observed quiescent cuts. No evidence of exclusive writership."""
    if reference is None:
        return "missing"
    early, latest = reference.early, reference.latest
    if (len(early) != sum(map(len, TABLES)) or len(latest) != len(early)
            or early == latest or any(old != new[:len(old)] for old, new in zip(early, latest))):
        return "conflict"
    actual = transaction_rows(root)
    if actual == latest:
        return "match"
    if actual == early:
        return "known-prefix"
    return "conflict"


@dataclass(frozen=True)
class Checkpoints:
    early: Path
    old: dict
    backup: Path
    sealed: dict
    cli: tuple
    application: dict
    reference: Reference


@pytest.fixture(scope="module")
def checkpoints(workspace):
    source, early, backup = [workspace / name for name in ("source", "early", "backup")]
    files = [path.relative_to(ROOT) for path in (ROOT / "app").glob("*.py")]
    files.extend(Path("fixtures") / (name + ".json") for name in FIXTURES)
    for name in files:
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, source / name)
    assert cli(source, "registry", *REGISTRY)["inserted"] == 2
    cli(source, "advisor", "--json", "--machines", "fixtures/machines.json", *JOB,
        "--now", "2026-12-19T06:00:00Z", *HISTORY)
    for stamp in (NOW, "2026-12-20T06:15:00Z"):
        cli(source, "capacity", *CAPACITY, "--now", stamp, *HISTORY)
    with pytest.MonkeyPatch.context() as patch, closing(sqlite3.connect(source / "drill.sqlite")) as db:
        patch.setattr(retrieval, "FIXTURES", source / "fixtures")
        drill.initialize(db)
        assert simulate(db, source, "one") == "recorded"
    with closing(sqlite3.connect(source / GATEWAY)) as db:
        gateway.initialize(db)
        end = START + timedelta(minutes=2)
        offers = tuple(gateway.Offer(**route.model_dump(), source_ref="fixture-prices",
                                     allowed=True, expires=end) for route in drill.OFFERS.values())
        gateway.register(db, gateway.Period(id="one", source="fixture", start=START, end=end,
                                            observed_at=START, budget_microusd=6, offers=offers))
    prefix = transaction_rows(source)
    old = copy_state(source, early, files)

    # Advance two independent ledgers between quiescent checkpoints.
    with pytest.MonkeyPatch.context() as patch, closing(sqlite3.connect(source / "drill.sqlite")) as db:
        patch.setattr(retrieval, "FIXTURES", source / "fixtures")
        assert simulate(db, source, "two", timeout=True) == "timeout"
    with closing(sqlite3.connect(source / GATEWAY)) as db:
        def script(attempt):
            if attempt.key == "interrupted":
                raise SystemExit
            if attempt.key == "timeout":
                return gateway.FixtureAdapter(api=gateway.FixtureCase.HANG)(attempt)
            return gateway.simulate(attempt)

        adapter = Mock(side_effect=script)
        assert submit(db, source, "paid", "fixture-api", adapter)["outcome"] == "used"
        assert submit(db, source, "timeout", "fixture-api", adapter)["outcome"] == "unknown"
        with pytest.raises(SystemExit):
            submit(db, source, "interrupted", "local-quote", adapter)
        assert adapter.call_count == 3
    expected = inspect_cli(source)
    original = probe(source)
    assert original["report"] == expected[0]
    reference = Reference(prefix, transaction_rows(source))
    sealed = copy_state(source, backup, files)
    assert old[GATEWAY] != sealed[GATEWAY] and old["drill.sqlite"] != sealed["drill.sqlite"]
    source.rename(workspace / "unavailable")
    return Checkpoints(early, old, backup, sealed, expected, original, reference)


@pytest.mark.parametrize("case, expected", [
    ("latest", "match"), ("early", "known-prefix"), ("missing", "missing"),
    ("reversed", "conflict"), ("mixed", "conflict"), ("changed", "conflict"),
    ("changed-latest", "conflict"), ("missing-table", "conflict"),
])
def test_independent_reference(workspace, checkpoints, monkeypatch, case, expected):
    source, hashes = checkpoints.backup, checkpoints.sealed
    reference = checkpoints.reference
    if case == "early":
        source, hashes = checkpoints.early, checkpoints.old
    elif case == "missing":
        reference = None
    elif case == "reversed":
        reference = Reference(reference.latest, reference.early)
    elif case == "missing-table":
        reference = Reference(reference.early, reference.latest[:-1])
    elif case == "changed-latest":
        # Only change the independent observation. Keep the original sealed target.
        attempts = reference.latest[-1]
        changed = tuple((*row[:-1], "unused") if row[1] == "paid" else row for row in attempts)
        assert changed != attempts and not reference.early[-1]
        reference = Reference(reference.early, (*reference.latest[:-1], changed))
        assert tuple(map(len, reference.latest)) == tuple(map(len, checkpoints.reference.latest))
    elif case in ("changed", "mixed"):
        source = workspace / ("candidate-" + case)
        shutil.copytree(checkpoints.backup, source)
        if case == "mixed":
            shutil.copyfile(checkpoints.early / GATEWAY, source / GATEWAY)
        else:
            # Prepare a separately sealed counterexample before read-only inspection.
            with closing(sqlite3.connect(source / GATEWAY)) as db, db:
                assert db.execute("UPDATE attempts SET state='unused' WHERE request='paid'").rowcount == 1
            assert tuple(map(len, transaction_rows(source))) == tuple(map(len, reference.latest))
        hashes = manifest(source, hashes)

    target = workspace / ("inspection-" + case)
    connect = sqlite3.connect
    opened = []

    def read_only(database, *, uri, **kwargs):
        assert uri is True and database.endswith("?mode=ro")
        opened.append(database)
        return connect(database, uri=uri, **kwargs)

    adapter = Mock(side_effect=AssertionError("unexpected dispatch"))
    monkeypatch.setattr(sqlite3, "connect", read_only)
    monkeypatch.setattr(gateway.FixtureAdapter, "__call__", adapter)
    monkeypatch.setattr(gateway, "simulate", adapter)
    expected_uris = [(target / name).resolve().as_uri() + "?mode=ro" for name in DATABASES]
    restore(source, target, hashes)
    assert opened == expected_uris
    opened.clear()
    assert compare_checkpoint(target, reference) == expected
    if case in ("missing", "reversed", "missing-table"):
        assert opened == []
    else:
        assert opened == expected_uris
    adapter.assert_not_called()
    verify(target, hashes)
    verify(source, hashes)


def test_restore_application(workspace, checkpoints, monkeypatch):
    restored = workspace / "restored"
    restore(checkpoints.backup, restored, checkpoints.sealed)
    assert inspect_cli(restored) == checkpoints.cli
    actual = probe(restored)
    assert actual == checkpoints.application
    assert actual["audit"] == [["one", "recorded"], ["two", "timeout"]]
    assert [(row[0], row[-1]) for row in actual["rows"]] == [
        ("interrupted", "reserved"), ("paid", "used"), ("timeout", "unknown")]
    assert [(state, a["key"]) for state, a in actual["pending"]] == [
        ("reserved", "interrupted"), ("unknown", "timeout")]
    balance = actual["balance"]
    assert balance["used_microusd"] == balance["held_microusd"] == 3
    assert not balance["live"] and not balance["billing_verified"]
    assert {o["provider"]: (o["used_calls"], o["held_calls"], o["remaining_calls"])
            for o in balance["offers"]} == {"fixture-api": (1, 1, 0), "local-quote": (0, 1, 1)}
    assert cli(restored, "registry", *REGISTRY)["unchanged"] == 2

    # Preserve the original drill retry checks on a disposable clone only.
    monkeypatch.setattr(retrieval, "FIXTURES", restored / "fixtures")
    with reader(restored / "drill.sqlite") as saved, closing(sqlite3.connect(":memory:")) as db:
        saved.backup(db)
        assert simulate(db, restored, "one") == "duplicate"
        assert simulate(db, restored, "two") == "recorded"
        assert simulate(db, restored, "three") == "no_route"
        assert db.execute("SELECT count(*), sum(cost) FROM receipts").fetchone() == (2, 0)
    verify(restored, checkpoints.sealed)
    verify(checkpoints.backup, checkpoints.sealed)


@pytest.mark.parametrize("damage", [*DATABASES, "context", "changed-row", "mixed-gateway",
                                     "mixed-drill", "extra-wal", "symlink"])
def test_reject_before_restore(workspace, checkpoints, damage):
    with tempfile.TemporaryDirectory(dir=workspace) as name:
        candidate, target = Path(name) / "candidate", Path(name) / "target"
        shutil.copytree(checkpoints.backup, candidate)
        if damage in DATABASES:
            (candidate / damage).rename(Path(name) / damage)
        elif damage == "context":
            (candidate / "fixtures/context.json").write_text("{}")
        elif damage == "changed-row":
            with closing(sqlite3.connect(candidate / GATEWAY)) as db, db:
                assert db.execute("UPDATE attempts SET state='unused' WHERE request='paid'").rowcount == 1
                assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        elif damage == "extra-wal":
            (candidate / (GATEWAY + "-wal")).write_bytes(b"unsealed")
        elif damage == "symlink":
            (candidate / GATEWAY).rename(Path(name) / GATEWAY)
            (candidate / GATEWAY).symlink_to(Path(name) / GATEWAY)
        else:
            ledger = GATEWAY if damage == "mixed-gateway" else "drill.sqlite"
            shutil.copyfile(checkpoints.early / ledger, candidate / ledger)
        with pytest.raises(ValueError, match="checkpoint mismatch"):
            restore(candidate, target, checkpoints.sealed)
        assert not target.exists()


def test_valid_older_checkpoint_is_inspection_only(workspace, checkpoints):
    restored = workspace / "older"
    with pytest.raises(ValueError, match="checkpoint mismatch"):
        restore(checkpoints.early, restored, checkpoints.sealed)
    # Even a complete match against its own manifest cannot establish freshness.
    restore(checkpoints.early, restored, checkpoints.old)
    assert inspect_cli(restored) == checkpoints.cli
    observed = probe(restored)
    assert observed["report"] == checkpoints.application["report"]
    assert observed["audit"] == [["one", "recorded"]]
    assert observed["rows"] == observed["pending"] == []
    assert observed["balance"]["used_microusd"] == observed["balance"]["held_microusd"] == 0
    assert observed["balance"] != checkpoints.application["balance"]
    verify(restored, checkpoints.old)
    verify(checkpoints.early, checkpoints.old)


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
