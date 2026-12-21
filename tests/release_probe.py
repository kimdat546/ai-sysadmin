"""Installed helper for the public, disposable Linux release rehearsal only."""
import asyncio
import fcntl
import json
import os
import socket
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from app import advisor, drill, gateway, retrieval
from app.api import create_app
from app.placement import Node

NOW = datetime.fromisoformat("2026-12-20T06:00:00+00:00")
FIX = retrieval.FIXTURES
REG, HISTORY, DRILL, LEDGER = map(Path, (
    "registry.sqlite", "decisions.sqlite", "drill.sqlite", "gateway.sqlite"))
SOURCES = ("--fixture", FIX / "dashboard.json", "--evidence", FIX / "capacity-limits.json",
           "--finance", FIX / "capacity-finance.json")
JOB = ("--ram-decimal-gb", "4", "--minutes", "30", "--privacy", "public")
PAID, FREE = "fixture-api", "local-quote"


def cli(module, *args, code=0):
    result = subprocess.run([sys.executable, "-I", "-B", "-m", "app." + module, *args],
                            timeout=6, capture_output=True)
    assert result.returncode == code and not result.stderr
    return json.loads(result.stdout)


async def health(broken=False):
    token = "public-fixture-" * 3
    api = create_app(REG, read_token=token, context_path=FIX / "context.json")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api),
                                 base_url="http://test.invalid", trust_env=False) as client:
        assert (await client.get("/report")).status_code == 401
        client.headers["Authorization"] = "Bearer " + token
        assert (await client.post("/resources")).status_code == 405
        response = await client.get("/health")
        if broken:
            assert response.status_code == 503 and response.json()["detail"] == "fixture fault"
            return
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "execution_enabled": False}
        report = cli("registry", "--db", REG, "--context", FIX / "context.json", "report")
        actual = (await client.get("/report")).json()
        for obj in (report, actual):
            for section in (obj, obj["policy"], obj["financial_observations"]):
                section.pop("as_of")
        assert actual == report and report["count"] == 2 and report["policy"]["default_action"] == "deny"


def decision():
    result = cli("capacity", *SOURCES, *JOB, "--now", NOW.isoformat())
    assert result["executed"] is False and result["execution_enabled"] is False
    assert result["decision"] == "recommend" and result["selected"] == "lab"
    row, = result["candidates"]
    assert row["eligible"] and not row["incidents"] and row["quota"]["remaining"] == 30
    evidence = row["evidence"]
    limits, = json.loads((FIX / "capacity-limits.json").read_bytes())["limits"]
    assert limits["id"] == row["id"] == result["selected"]
    node = Node.model_validate_json(json.dumps({
        **{k: evidence[k] for k in Node.model_fields if k != "cost"}, "cost": limits["cost"]}))
    job = advisor.Job(**{k: result["job"][k] for k in advisor.Job.model_fields})
    assert job.required_mib == 4578
    placement = drill.Request(job=job, nodes=(node,), **{
        k: result["job"][k] for k in ("cpu", "disk_mib", "privacy")})
    assert drill.schedule(placement, NOW)["selected"] == result["selected"]
    return placement


def task(placement, key, route=PAID):
    work = drill.Task(key=key, placement=placement, action="quote-handover",
                      target=placement.nodes[0].id, routes=(drill.OFFERS[route],))
    approval = drill.MockApproval(scope=work.scope(), issued=NOW, expires=NOW + timedelta(minutes=1),
                                  limit_microusd=3)
    return work, approval


def seed():
    assert cli("registry", "--db", REG, "import", FIX / "resources.json")["inserted"] == 2
    asyncio.run(health())
    with closing(sqlite3.connect(DRILL)) as log:
        drill.initialize(log)
    with closing(sqlite3.connect(LEDGER)) as db:
        gateway.initialize(db)
        end = NOW + timedelta(minutes=2)
        offers = tuple(gateway.Offer(**r.model_dump(), source_ref="demo-price", allowed=True, expires=end)
                       for r in drill.OFFERS.values())
        gateway.register(db, gateway.Period(id="one", source="fixture", start=NOW, end=end,
                                            observed_at=NOW, budget_microusd=6, offers=offers))
    args = (*JOB, "--now", NOW.isoformat(), "--history", HISTORY)
    missing = cli("capacity", *SOURCES[:-2], *args)
    assert missing["decision"] == "queue" and missing["selected"] is None
    assert {"billing_unknown", "quota_unknown"} <= set(missing["candidates"][0]["reasons"])
    assert cli("capacity", *SOURCES, *args, "--minutes", "0", code=2)["executed"] is False
    assert len(advisor.read_history(HISTORY)) == 1


def balances(db, after=False):
    statement = gateway.statement(db, NOW)
    assert [statement[k + "_microusd"] for k in ("used", "held", "remaining")] == [3, 3, 0]
    assert {r["provider"]: (r["used_calls"], r["held_calls"], r["remaining_calls"])
            for r in statement["offers"]} == {PAID: (1, 1, 0), FREE: (int(after), 1, int(not after))}
    assert {(a.key, state) for state, a in gateway.pending(db)} == {
        ("uncertain", "unknown"), ("interrupted", "reserved")}


def advance():
    question = "4 GB RAM trong 30 phút, chạy ở đâu?"
    answer = cli("consult", question, *SOURCES, "--privacy", "public", "--now", NOW.isoformat())
    assert not answer["model_called"] and answer["kind"] == "rules" and answer["selected"] == "lab"
    for minute, expected in ((0, "recommend"), (15, "queue")):
        plan = cli("capacity", *SOURCES, *JOB, "--now", (NOW + timedelta(minutes=minute)).isoformat(),
                   "--history", HISTORY)
        assert plan["decision"] == expected and not plan["executed"]
    assert "stale" in plan["candidates"][0]["reasons"] and plan["selected"] is None
    placement = decision()
    work, approval = task(placement, "handover")

    with closing(sqlite3.connect(LEDGER)) as db, closing(sqlite3.connect(DRILL)) as log:
        adapter = Mock()
        for job, permit, time, outcome in (
            (work, approval, approval.expires, "denied"),
            (work, approval.model_copy(update={"scope": "0" * 64}), NOW, "denied"),
            (*task(placement.model_copy(update={"privacy": "private"}), "private"), NOW, "no_route"),
            (*task(placement.model_copy(update={"nodes": (placement.nodes[0].model_copy(
                update={"access": "deny"}),)}), "blocked"), NOW, "unplaced"),
        ):
            reply = gateway.execute(db, job, permit, lambda: time, adapter=adapter)
            assert reply["outcome"] == outcome
        adapter.assert_not_called()
        assert gateway.estimate(db, work, approval, NOW)["outcome"] == "eligible"

        def quote(attempt):
            assert attempt.key == work.key and attempt.scope == approval.scope
            result = drill.execute(log, work, approval, lambda: NOW, budget_microusd=6)
            assert result["outcome"] == "recorded" and "[hd-01]" in result["answer"]
            return gateway.Result.USED

        adapter.side_effect = quote
        for _ in range(2):
            assert gateway.execute(db, work, approval, lambda: NOW, adapter=adapter)["outcome"] == "used"
        adapter.assert_called_once()
        adapter.side_effect = TimeoutError
        assert gateway.execute(db, *task(placement, "uncertain"), lambda: NOW,
                               adapter=adapter)["outcome"] == "unknown"
        adapter.side_effect = SystemExit
        with pytest.raises(SystemExit):
            gateway.execute(db, *task(placement, "interrupted", FREE), lambda: NOW, adapter=adapter)
        assert adapter.call_count == 3
        balances(db)
        assert drill.ledger_usage(log) == (3, {PAID: 1})


def inspect(early):
    asyncio.run(health())
    rows = cli("advisor", "--show-history", "--history", HISTORY, "--json")
    assert [r["decision"] for r in rows] == (["queue"] if early else ["queue", "recommend", "queue"])
    if not early:
        assert rows[1]["selected"] == "lab" and rows[1]["job"]["required_mib_with_headroom"] == 4578
    for path in (REG, HISTORY, DRILL, LEDGER):
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                db.execute("CREATE TABLE forbidden(x)")
            if path == DRILL:
                assert drill.ledger_usage(db) == ((0, {}) if early else (3, {PAID: 1}))
    with gateway.open_restore(LEDGER) as db:
        if early:
            assert not gateway.pending(db) and gateway.statement(db, NOW)["remaining_microusd"] == 6
        else:
            balances(db)
        adapter = Mock()
        request = decision()
        for key in ("handover", "fresh"):
            with pytest.raises(PermissionError, match="restore"):
                gateway.execute(db, *task(request, key), lambda: NOW, adapter=adapter)
        for state, attempt in gateway.pending(db):
            with pytest.raises(PermissionError, match="restore"):
                if state == "unknown":
                    gateway.reconcile(db, attempt, gateway.Result.UNUSED)
                else:
                    gateway.recover(db, gateway.FixtureReceipt(
                        source="fixture", **vars(attempt), used_calls=0, charged_microusd=0))
        adapter.assert_not_called()
        assert db.total_changes == 0


def upgrade():
    work, approval = task(decision(), "during", FREE)
    with closing(sqlite3.connect(LEDGER)) as db, closing(sqlite3.connect(DRILL)) as log:
        balances(db)

        def record(attempt):
            result = drill.execute(log, work, approval, lambda: NOW, budget_microusd=6)
            assert result["outcome"] == "recorded"
            return gateway.Result.USED

        assert gateway.execute(db, work, approval, lambda: NOW, adapter=record)["outcome"] == "used"
        balances(db, after=True)
    asyncio.run(health(broken=True))


def rollback():
    asyncio.run(health())
    request = decision()
    with closing(sqlite3.connect(LEDGER)) as db, closing(sqlite3.connect(DRILL)) as log:
        balances(db, after=True)
        adapter = Mock()
        for key, provider, outcome in (
            ("handover", PAID, "used"), ("uncertain", PAID, "unknown"),
            ("interrupted", FREE, "reserved"), ("during", FREE, "used"),
            ("during", PAID, "conflict"), ("next", FREE, "no_route"), ("next", PAID, "no_route"),
        ):
            result = gateway.execute(db, *task(request, key, provider), lambda: NOW, adapter=adapter)
            assert result["outcome"] == outcome
        adapter.assert_not_called()
        assert drill.ledger_usage(log) == (3, {PAID: 1, FREE: 1})
        balances(db, after=True)


if __name__ == "__main__":
    mode, hidden, source, lock = sys.argv[1:]
    assert __debug__ and sys.flags.isolated and "sitecustomize" in sys.modules
    assert os.getuid() and len(os.sched_getaffinity(0)) == 2
    assert [name for _, name in socket.if_nameindex()] == ["lo"]
    assert Path(sys.prefix) != Path(sys.base_prefix) and Path(sys.prefix).parent == Path.cwd().parent
    assert FIX.is_relative_to(sys.prefix) and Path(httpx.__file__).is_relative_to(sys.prefix)
    assert all(Path(m.__file__).is_relative_to(sys.prefix) for n, m in sys.modules.items()
               if n == "app" or n.startswith("app."))
    for name in ("app/api.py", "runtime/pyvenv.cfg", "fixtures/context.json"):
        with pytest.raises(PermissionError):
            (Path(hidden) / name).read_bytes()
    if mode not in ("seed", "advance"):
        for name in (REG, HISTORY, DRILL, LEDGER):
            with pytest.raises(FileNotFoundError):
                (Path(source) / "state" / name).read_bytes()
        assert not Path(source).exists()
    with open(lock, "rb") as competitor, pytest.raises(BlockingIOError):
        fcntl.flock(competitor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if mode in ("latest", "early"):
        inspect(mode == "early")
    else:
        {"seed": seed, "advance": advance, "upgrade": upgrade, "rollback": rollback}[mode]()
