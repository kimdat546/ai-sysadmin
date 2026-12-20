import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import drill
from app.consult import consult as original
from app.drill import MockApproval, Request, Route, Task, execute, initialize

NOW = datetime(2026, 12, 20, 5, 1, tzinfo=timezone.utc)
REQ = Request.model_validate_json(Path("fixtures/placement.json").read_bytes())
LOCAL = Route(provider="local-quote", model="lookup", available=True,
              cost_per_call_microusd=0, remaining_calls=2)
API = Route(provider="fixture-api", model="demo", available=True,
            cost_per_call_microusd=3, remaining_calls=2)


def task(**kw):
    return Task(**(dict(key="one", action="quote-handover", placement=REQ,
                        target="demo-a", routes=(API, LOCAL)) | kw))


def run(db, job, *, limit=3, clock=lambda: NOW, scope=None, budget=3):
    approval = MockApproval(scope=scope or job.scope(), issued=NOW,
                            expires=NOW + timedelta(minutes=1), limit_microusd=limit)
    return execute(db, job, approval, clock, budget_microusd=budget)["outcome"]


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as conn:
        initialize(conn)
        yield conn


def test_restore(db, tmp_path):
    assert run(db, task()) == "recorded"
    assert db.execute("SELECT provider,cost FROM receipts").fetchone() == ("local-quote", 0)
    with closing(sqlite3.connect(tmp_path / "backup.db")) as backup:
        db.backup(backup)
        with closing(sqlite3.connect(":memory:")) as restored:
            backup.backup(restored)
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert run(restored, task()) == "duplicate"
            assert run(restored, task(routes=(LOCAL,))) == "conflict"
            assert restored.execute("SELECT count(*) FROM receipts").fetchone() == (1,)


def test_rollback_and_retry(db):
    clock = iter([NOW, NOW + timedelta(seconds=5)])
    assert run(db, task(), clock=lambda: next(clock)) == "timeout"
    assert run(db, task()) == "recorded"
    assert db.execute("SELECT outcome FROM audit ORDER BY rowid").fetchall() == [
        ("timeout",), ("recorded",)]


def test_scope_expiry_and_target(db):
    assert run(db, task(), scope="0"*64) == "denied"
    assert run(db, task(), clock=lambda: NOW + timedelta(minutes=1)) == "denied"
    assert run(db, task(target="other")) == "unplaced"
    with pytest.raises(ValueError):
        task(action="shell")


def test_health(db, monkeypatch):
    monkeypatch.setattr(drill, "consult", lambda *a: original("không rõ", a[1]))
    assert run(db, task()) == "unhealthy"


def test_budget(db):
    public = REQ.model_copy(update={"privacy": "public"})
    job = task(placement=public, routes=(API,))
    assert run(db, job, budget=0) == "no_route"
    assert run(db, job, limit=2) == "no_route"
    assert run(db, job) == "recorded"
    assert run(db, task(key="two", placement=public, routes=(API,))) == "no_route"


@pytest.mark.parametrize("change", [{"available": False}, {"provider": "subscription"},
                                    {"remaining_calls": None}, {"remaining_calls": 0},
                                    {"cost_per_call_microusd": None}])
def test_denied(db, change):
    assert run(db, task(routes=(LOCAL.model_copy(update=change),))) == "no_route"


def test_fallback_and_quota(db):
    public = REQ.model_copy(update={"privacy": "public"})
    for key in ("one", "two"):
        assert run(db, task(key=key, placement=public), limit=0) == "recorded"
    assert run(db, task(key="three", placement=public), limit=0) == "no_route"
    assert db.execute("SELECT sum(cost) FROM receipts").fetchone() == (0,)


def test_two_clients_one_budget(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / "ledger.db"
    with closing(sqlite3.connect(path)) as conn:
        initialize(conn)
    barrier = Barrier(2)

    def try_once(key):
        with closing(sqlite3.connect(path)) as conn:
            job = task(key=key, placement=REQ.model_copy(update={"privacy": "public"}), routes=(API,))
            barrier.wait(timeout=3)
            return run(conn, job)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(try_once, ["first", "second"])) == ["no_route", "recorded"]
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT sum(cost) FROM receipts").fetchone() == (3,)


@pytest.mark.parametrize("change", [{"model": "different"}, {"cost_per_call_microusd": 0},
                                    {"remaining_calls": 3}])
def test_offer_cannot_be_repriced(db, change):
    job = task(placement=REQ.model_copy(update={"privacy": "public"}),
               routes=(API.model_copy(update=change),))
    assert run(db, job) == "no_route"


def test_expiry_during_drill_rolls_back_receipt(db):
    boundary = NOW + timedelta(minutes=14)
    start = boundary - timedelta(microseconds=1)
    job = task()
    approval = MockApproval(scope=job.scope(), issued=start, expires=start + timedelta(minutes=1),
                            limit_microusd=0)
    ticks = iter([start, boundary])
    assert execute(db, job, approval, lambda: next(ticks))["outcome"] == "timeout"
    assert execute(db, job, approval, lambda: boundary)["outcome"] == "unplaced"
    assert db.execute("SELECT count(*) FROM receipts").fetchone() == (0,)


@pytest.mark.parametrize("damage", [
    "UPDATE receipts SET cost=0",
    "UPDATE receipts SET provider='local-quote'",
    "UPDATE receipts SET source='unrelated'",
    "UPDATE receipts SET stamp='2026-12-20T05:01:01+00:00'",
    "DELETE FROM receipts",
    "DELETE FROM audit",
    "UPDATE audit SET scope='invalid'",
    "INSERT INTO audit SELECT * FROM audit",
])
def test_inconsistent_restored_ledger_blocks_retry(db, damage):
    public = REQ.model_copy(update={"privacy": "public"})
    assert run(db, task(placement=public, routes=(API,))) == "recorded"
    with closing(sqlite3.connect(":memory:")) as restored:
        db.backup(restored)
        with restored:
            restored.execute(damage)
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        before = restored.total_changes
        with pytest.raises(ValueError, match="ledger"):
            run(restored, task(key="two", placement=public, routes=(API,)))
        assert restored.total_changes == before
