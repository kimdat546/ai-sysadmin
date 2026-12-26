"""Public fixed-price simulation, including races against durable reservations."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from hashlib import sha256
import os
from pathlib import Path
import select
import signal
import sqlite3
import subprocess
import sys
from threading import Barrier, Event
from time import monotonic
from unittest.mock import ANY, Mock

import pytest

from app import _gateway_worker as worker, consult, drill, gateway as g

NOW = datetime.fromisoformat("2026-12-20T05:01:00Z")
MINUTE = timedelta(minutes=1)
REQUEST = drill.Request.model_validate_json(Path("fixtures/placement.json").read_bytes())
API = drill.OFFERS["fixture-api"]
LOCAL = drill.OFFERS["local-quote"]
PLAN = drill.Route(provider="subscription", model="demo", available=True,
                   cost_per_call_microusd=0, remaining_calls=50)


def offer(route, **changes):
    return g.Offer(**(route.model_dump() | dict(source_ref="mock-prices",
                     allowed=route != PLAN, expires=NOW + MINUTE) | changes))


def period(*offers, **changes):
    return g.Period(**(dict(id="one", source="fixture", start=NOW - MINUTE, end=NOW + 2 * MINUTE,
                            observed_at=NOW, budget_microusd=3,
                            offers=offers or (offer(API), offer(LOCAL), offer(PLAN))) | changes))


def task(key="req", routes=(API,), **updates):
    return drill.Task(**(dict(key=key, action="quote-handover", target="demo-a",
                              placement=REQUEST.model_copy(update={"privacy": "public"}),
                              routes=routes) | updates))


def approval(job, **updates):
    return drill.MockApproval(**(dict(scope=job.scope(), limit_microusd=3, issued=NOW,
                                     expires=NOW + 4 * MINUTE) | updates))


def run(db, job, adapter=g.simulate, now=NOW, **changes):
    return g.execute(db, job, approval(job, **changes), lambda: now, adapter=adapter)


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as conn:
        g.initialize(conn)
        yield conn


def test_channels_estimate_and_idempotency(db):
    g.register(db, period())
    before = g.statement(db, NOW)
    api, local, plan = before["offers"]
    assert [r["channel"] for r in (api, local, plan)] == ["api", "local", "subscription"]
    assert api["model"] == plan["model"] == "demo" and local["model"] == "lookup"
    assert not plan["allowed"] and not before["billing_verified"] and not before["live"]
    assert run(db, task(routes=(PLAN,)))["outcome"] == "no_route"
    job = task(routes=(PLAN, API, LOCAL))
    estimate = g.estimate(db, job, approval(job), NOW)
    assert estimate["outcome"] == "eligible" and estimate["attempt"].estimate_microusd == 3
    assert g.statement(db, NOW) == before
    adapter = Mock(return_value=g.Result.USED)
    receipt = run(db, job, adapter)
    assert receipt["outcome"] == "used" and receipt["attempt"] == estimate["attempt"]
    assert run(db, job, adapter) == receipt
    assert run(db, task(routes=(LOCAL, API)), adapter)["outcome"] == "conflict"
    assert run(db, task(target="other"), adapter)["outcome"] == "conflict"
    assert run(db, job, adapter, scope="0" * 64)["outcome"] == "denied"
    adapter.assert_called_once_with(estimate["attempt"])
    balance = g.statement(db, NOW)
    assert balance["used_microusd"] == 3 and balance["remaining_microusd"] == 0
    assert [o["remaining_calls"] for o in balance["offers"]] == [1, 2, 50]


@pytest.mark.parametrize("change", [dict(cost_per_call_microusd=None), dict(remaining_calls=None),
                                    dict(allowed=False), dict(available=False), dict(remaining_calls=0)])
def test_missing_or_denied(db, change):
    g.register(db, period(offer(API, **change), offer(LOCAL)))
    adapter = Mock(return_value=g.Result.USED)
    assert run(db, task(), adapter)["outcome"] == "no_route"
    api, local = g.statement(db, NOW)["offers"]
    assert all(api[k] == v for k, v in change.items())
    assert local["cost_per_call_microusd"] == 0
    job = task(routes=(API, LOCAL))
    assert run(db, job, adapter)["attempt"].provider == "local-quote"
    adapter.assert_called_once()


@pytest.mark.parametrize("change", [dict(cost_per_call_microusd=0), dict(remaining_calls=3),
                                    dict(model="lookup"), dict(cost_per_call_microusd=None)])
def test_caller_cannot_change_price_or_allowance(db, change):
    g.register(db, period())
    assert run(db, task(routes=(API.model_copy(update=change),)))["outcome"] == "no_route"


def test_bad_registry(db):
    for change in (dict(cost_per_call_microusd=0), dict(remaining_calls=3), dict(model="lookup")):
        with pytest.raises(ValueError):
            offer(API, **change)
    with pytest.raises(ValueError):
        offer(PLAN, allowed=True)
    with pytest.raises(ValueError):
        period(offer(API), offer(API))
    for change in (dict(budget_microusd=True), dict(source="live"), dict(end=NOW)):
        with pytest.raises(ValueError):
            period(**change)
    assert run(db, task())["outcome"] == "inactive"


def test_scope_placement_privacy_and_per_call(db):
    g.register(db, period())
    adapter = Mock()
    assert run(db, task(), adapter, expires=NOW)["outcome"] == "denied"
    assert run(db, task(), adapter, expires=NOW + 6 * MINUTE)["outcome"] == "denied"
    assert run(db, task(), adapter, limit_microusd=2)["outcome"] == "no_route"
    assert run(db, task(placement=REQUEST), adapter)["outcome"] == "no_route"
    assert run(db, task(target="other"), adapter)["outcome"] == "unplaced"
    adapter.assert_not_called()


def test_period_boundaries_and_old_request(db):
    g.register(db, period())
    with pytest.raises(ValueError, match="overlapping"):
        g.register(db, period(id="reset"))
    later = NOW + 2 * MINUTE
    g.register(db, period(offer(API, expires=later + MINUTE), id="two", start=later,
                          observed_at=later, end=later + MINUTE))
    assert run(db, task(), now=NOW - MINUTE, issued=NOW - MINUTE)["outcome"] == "inactive"
    first = run(db, task())
    assert first["outcome"] == "used"
    assert g.statement(db, NOW + MINUTE)["offers"][0]["remaining_calls"] is None
    assert run(db, task("second"), now=NOW + MINUTE)["outcome"] == "no_route"
    assert run(db, task(), now=later) == first
    assert g.statement(db, later)["used_microusd"] == 0
    assert run(db, task("second"), now=later)["attempt"].period == "two"
    assert run(db, task("third"), now=later + MINUTE)["outcome"] == "inactive"
    assert g.statement(db, later + MINUTE)["remaining_microusd"] is None


@pytest.mark.parametrize("response", [TimeoutError(), RuntimeError(), None, "unused", g.Result.UNKNOWN])
def test_unknown_holds_budget_and_blocks_fallback_after_restore(db, response):
    g.register(db, period())
    adapter = Mock(side_effect=[response])
    job = task(routes=(API, LOCAL))
    result = run(db, job, adapter)
    assert result["outcome"] == "unknown"
    with closing(sqlite3.connect(":memory:")) as restored:
        db.backup(restored)
        assert run(restored, job, adapter) == result
        assert run(restored, task("two"), adapter)["outcome"] == "no_route"
        balance = g.statement(restored, NOW)
        assert balance["held_microusd"] == 3 and balance["used_microusd"] == 0
        assert balance["offers"][0]["held_calls"] == 1
        assert balance["offers"][1]["remaining_calls"] == 2
        with pytest.raises(ValueError):
            g.reconcile(restored, replace(result["attempt"], scope="other"), g.Result.UNUSED)
        for _ in range(2):
            g.reconcile(restored, result["attempt"], g.Result.USED)
        with pytest.raises(ValueError):
            g.reconcile(restored, result["attempt"], g.Result.UNUSED)
        assert run(restored, job, adapter)["outcome"] == "used"
        balance = g.statement(restored, NOW)
        assert balance["used_microusd"] == 3 and balance["held_microusd"] == 0
    adapter.assert_called_once()


def test_zero_cost_timeout_still_holds_quota(db):
    g.register(db, period(offer(LOCAL, remaining_calls=1), budget_microusd=0))
    adapter = Mock(side_effect=TimeoutError())
    first, second = (task(key, routes=(LOCAL,)) for key in ("first", "second"))
    pending = run(db, first, adapter)
    assert run(db, second, adapter)["outcome"] == "no_route"
    adapter.assert_called_once()
    g.reconcile(db, pending["attempt"], g.Result.UNUSED)
    assert run(db, first, adapter)["outcome"] == "unused"
    assert run(db, second)["outcome"] == "used"
    adapter.assert_called_once()


@pytest.mark.parametrize("gate", ["allowed", "permission", "expiry", "timeout", "approval", "privacy"])
def test_recheck_before_fallback(db, gate):
    api = offer(API, allowed=gate != "permission",
                expires=NOW + timedelta(seconds=1) if gate == "expiry" else NOW + MINUTE)
    g.register(db, period(offer(LOCAL), api))
    job = task(routes=(LOCAL, LOCAL, API), placement=REQUEST if gate == "privacy" else task().placement)
    adapter = Mock(side_effect=[g.Result.UNUSED, g.Result.USED])
    ticks = iter([NOW, NOW + timedelta(seconds=5 if gate == "timeout" else 1)])
    auth = approval(job, expires=NOW + timedelta(seconds=1) if gate == "approval" else NOW + MINUTE)
    response = g.execute(db, job, auth, lambda: next(ticks), adapter=adapter)
    assert run(db, job, adapter) == response
    expected = ["local-quote", "fixture-api"] if gate == "allowed" else ["local-quote"]
    assert [call.args[0].provider for call in adapter.call_args_list] == expected
    assert response["outcome"] == ("used" if gate == "allowed" else "unused")
    assert g.statement(db, NOW)["used_microusd"] == (3 if gate == "allowed" else 0)


@pytest.mark.parametrize("same_key,cap,calls", [(True, 6, 2), (False, 3, 2), (False, 6, 1)])
def test_unfinished_call_visible_to_another_writer(tmp_path, same_key, cap, calls):
    path = tmp_path / "simulation.sqlite"
    started, release = Event(), Event()
    with closing(sqlite3.connect(path)) as db:
        g.initialize(db)
        g.register(db, period(offer(API, remaining_calls=calls), budget_microusd=cap))

        def slow(attempt):
            started.set()
            assert release.wait(timeout=6)
            return g.Result.USED

        def first():
            with closing(sqlite3.connect(path)) as other:
                return run(other, task(), slow)

        with ThreadPoolExecutor(max_workers=1) as workers:
            future = workers.submit(first)
            try:
                assert started.wait(timeout=3)
                adapter = Mock()
                next_job = task() if same_key else task("other")
                reply = run(db, next_job, adapter)
                assert reply["outcome"] == ("reserved" if same_key else "no_route")
                assert g.statement(db, NOW)["held_microusd"] == 3
                adapter.assert_not_called()
            finally:
                release.set()
            assert future.result()["outcome"] == "used"
        assert g.statement(db, NOW)["used_microusd"] == 3


def test_simultaneous_writers(tmp_path):
    path = tmp_path / "simulation.sqlite"
    with closing(sqlite3.connect(path)) as db:
        g.initialize(db)
        g.register(db, period())
    barrier = Barrier(4)

    def submit(key):
        with closing(sqlite3.connect(path)) as other:
            barrier.wait(timeout=5)
            return run(other, task(key))["outcome"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(submit, ["a", "b", "c", "d"])) == ["no_route"] * 3 + ["used"]


def test_crash_never_replays_unresolved_call(db):
    g.register(db, period())
    with pytest.raises(KeyboardInterrupt):
        run(db, task(), Mock(side_effect=KeyboardInterrupt()))
    assert run(db, task())["outcome"] == "reserved"
    assert g.statement(db, NOW)["held_microusd"] == 3


def test_old_drill_is_separate_and_consult_remains_free(db, monkeypatch):
    g.register(db, period())
    before = g.statement(db, NOW)
    forbidden = Mock(side_effect=AssertionError())
    monkeypatch.setattr(g, "execute", forbidden)
    monkeypatch.setattr(g, "estimate", forbidden)
    result = consult.consult("Bàn giao ca", "2026-12-19T12:00:00Z")
    assert not result.called and result.final.reason == "no_responder"
    assert g.statement(db, NOW) == before
    forbidden.assert_not_called()
    with closing(sqlite3.connect(":memory:")) as old:
        drill.initialize(old)
        job = task()
        assert drill.execute(old, job, approval(job), lambda: NOW, budget_microusd=3)["outcome"] == "recorded"
        with pytest.raises(ValueError, match="empty gateway"):
            g.initialize(old)
        assert drill.execute(old, job, approval(job), lambda: NOW, budget_microusd=3)["outcome"] == "duplicate"
        assert drill.ledger_usage(old)[0] == 3


def test_preview_does_not_bypass_later_budget_check(db):
    g.register(db, period())
    job = task()
    assert g.estimate(db, job, approval(job), NOW)["outcome"] == "eligible"
    assert run(db, task("other"))["outcome"] == "used"
    assert run(db, job)["outcome"] == "no_route"
    assert g.statement(db, NOW)["remaining_microusd"] == 0


def test_failure_to_record_final_receipt_cannot_free_reservation(db):
    g.register(db, period())
    db.execute("""CREATE TRIGGER failed_write BEFORE UPDATE ON attempts
                  BEGIN SELECT RAISE(ABORT, 'write failure'); END""")
    adapter = Mock(return_value=g.Result.USED)
    job = task(routes=(API, LOCAL))
    with pytest.raises(sqlite3.IntegrityError, match="write failure"):
        run(db, job, adapter)
    assert not db.in_transaction
    assert run(db, job, adapter)["outcome"] == "reserved"
    assert run(db, task("another"), adapter)["outcome"] == "no_route"
    adapter.assert_called_once()


def test_lost_budget_during_non_use_prevents_paid_fallback(db):
    g.register(db, period())

    def other_work(attempt):
        assert not db.in_transaction
        assert run(db, task("other"))["outcome"] == "used"
        return g.Result.UNUSED

    adapter = Mock(side_effect=other_work)
    job = task(routes=(LOCAL, API))
    assert run(db, job, adapter)["outcome"] == "unused"
    adapter.assert_called_once()
    assert g.statement(db, NOW)["used_microusd"] == 3


def test_invalid_ledger_and_reinitialization(db):
    g.register(db, period())
    assert run(db, task())["outcome"] == "used"
    with pytest.raises(ValueError):
        g.initialize(db)
    with db:
        db.execute("UPDATE attempts SET estimate=0")
    with pytest.raises(ValueError, match="ledger"):
        run(db, task("other"))
    assert not db.in_transaction


def receipt(attempt, used=1):
    return g.FixtureReceipt(source="fixture", **vars(attempt), used_calls=used,
                            charged_microusd=used * attempt.estimate_microusd)


@pytest.mark.parametrize("used", [0, 1])
def test_process_exit_reopen_and_recover(tmp_path, used):
    path = tmp_path / "crash.sqlite"
    later = NOW + 2 * MINUTE
    with closing(sqlite3.connect(path)) as db:
        g.initialize(db)
        g.register(db, period())
        g.register(db, period(offer(API, expires=later + MINUTE), id="two", start=later,
                              observed_at=later, end=later + MINUTE))
    # Exit inside the adapter, bypassing Python cleanup and SQLite settlement.
    child = """
import os, runpy, sqlite3, sys
suite = runpy.run_path(sys.argv[1])
suite['run'](sqlite3.connect(sys.argv[2]), suite['task'](), lambda attempt: os._exit(73))
"""
    proc = subprocess.run([sys.executable, "-B", "-c", child, str(Path(__file__).resolve()), str(path)],
                          timeout=12, capture_output=True)
    assert proc.returncode == 73
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        (state, attempt), = g.pending(db)
        assert state == "reserved" and attempt.period == "one"
        assert g.statement(db, NOW + MINUTE)["held_microusd"] == 3
        assert g.statement(db, later)["held_microusd"] == 0
        assert db.total_changes == 0
    with closing(sqlite3.connect(path)) as db:
        adapter = Mock()
        assert run(db, task(), adapter, now=later)["outcome"] == "reserved"
        assert run(db, task(routes=(LOCAL,)), adapter, now=later)["outcome"] == "conflict"
        assert g.pending(db) == [(state, attempt)]
        with pytest.raises(ValueError):
            g.reconcile(db, attempt, g.Result.UNUSED)
        proof = receipt(attempt, used)
        for change in [dict(scope="0"*64), dict(period="two"), dict(key="other"),
                       dict(provider="subscription"), dict(model="lookup"),
                       dict(estimate_microusd=0, charged_microusd=0),
                       dict(charged_microusd=2), dict(used_calls=2, charged_microusd=6),
                       dict(used_calls=True), dict(source="live")]:
            with pytest.raises(ValueError):
                g.recover(db, g.FixtureReceipt(**(proof.model_dump() | change)))
        assert g.pending(db) == [(state, attempt)]
        g.recover(db, proof)
        before = db.total_changes
        g.recover(db, proof)
        assert db.total_changes == before
        with pytest.raises(ValueError):
            g.recover(db, receipt(attempt, 1 - used))
        assert not g.pending(db)
        old = g.statement(db, NOW)
        assert old["held_microusd"] == 0 and old["used_microusd"] == 3 * used
        assert old["offers"][0]["remaining_calls"] == 2 - used
        assert g.statement(db, later)["remaining_microusd"] == 3
        assert run(db, task(), adapter, now=later)["outcome"] == ("used" if used else "unused")
        adapter.assert_not_called()


def test_recovery_cannot_release_active_call(tmp_path):
    path = tmp_path / "active.sqlite"
    with closing(sqlite3.connect(path)) as db:
        g.initialize(db)
        g.register(db, period())

        def blocked(attempt):
            with closing(sqlite3.connect(path)) as other:
                assert g.pending(other) == [("reserved", attempt)]
                with pytest.raises(BlockingIOError):
                    g.recover(other, receipt(attempt, 0))
                assert run(other, task("two"))["outcome"] == "no_route"
            return g.Result.USED

        assert run(db, task(), blocked)["outcome"] == "used"
        assert g.statement(db, NOW)["used_microusd"] == 3


def test_competing_final_receipts(tmp_path):
    path = tmp_path / "race.sqlite"
    with closing(sqlite3.connect(path)) as db:
        g.initialize(db)
        g.register(db, period())
        with pytest.raises(KeyboardInterrupt):
            run(db, task(), Mock(side_effect=KeyboardInterrupt()))
        (_, attempt), = g.pending(db)
    barrier = Barrier(2)

    def settle(used):
        with closing(sqlite3.connect(path)) as db:
            barrier.wait(timeout=5)
            try:
                g.recover(db, receipt(attempt, used))
            except (BlockingIOError, ValueError):
                return None
            return used

    with ThreadPoolExecutor(max_workers=2) as pool:
        winner, = [n for n in pool.map(settle, [0, 1]) if n is not None]
    with closing(sqlite3.connect(path)) as db:
        g.recover(db, receipt(attempt, winner))
        with pytest.raises(ValueError):
            g.recover(db, receipt(attempt, 1 - winner))
        assert not g.pending(db)
        assert g.statement(db, NOW)["used_microusd"] == 3 * winner


def test_pending_zero_price_and_unknown_have_distinct_paths(tmp_path):
    with closing(sqlite3.connect(tmp_path / "mixed.sqlite")) as db:
        g.initialize(db)
        g.register(db, period())
        unknown = run(db, task("api"), Mock(side_effect=TimeoutError()))["attempt"]
        with pytest.raises(KeyboardInterrupt):
            run(db, task("local", (LOCAL,)), Mock(side_effect=KeyboardInterrupt()))
        first, second = g.pending(db)
        assert first == ("unknown", unknown)
        state, local = second
        assert state == "reserved" and local.estimate_microusd == 0
        with pytest.raises(ValueError):
            g.recover(db, receipt(unknown, 0))
        g.recover(db, receipt(local, 1))
        assert g.statement(db, NOW)["offers"][1]["used_calls"] == 1
        assert g.pending(db) == [first]
        g.reconcile(db, unknown, g.Result.UNUSED)
        assert not g.pending(db)


def test_recovery_requires_file_and_consistent_ledger(db, tmp_path):
    with closing(sqlite3.connect(tmp_path / "bad.sqlite")) as disk:
        g.initialize(disk)
        for conn in (db, disk):
            g.register(conn, period())
            with pytest.raises(KeyboardInterrupt):
                run(conn, task(), Mock(side_effect=KeyboardInterrupt()))
        (_, attempt), = g.pending(db)
        proof = receipt(attempt, 0)
        with pytest.raises(ValueError, match="file-backed"):
            g.recover(db, proof)
        with disk:
            disk.execute("UPDATE attempts SET estimate=0")
        with pytest.raises(ValueError, match="ledger"):
            g.recover(disk, proof)
        for conn in (db, disk):
            assert g.pending(conn)[0][0] == "reserved"


def snapshot(source, path):
    with closing(sqlite3.connect(path)) as target:
        source.backup(target)
    return sha256(path.read_bytes()).digest()


@contextmanager
def inspect_copy(path, digest):
    assert sha256(path.read_bytes()).digest() == digest
    with g.open_restore(path) as copy:
        assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        yield copy
        assert copy.total_changes == 0 and not copy.in_transaction
    assert sha256(path.read_bytes()).digest() == digest
    assert not Path(str(path) + ".workers").exists()


def check_usage(db, *, used=0, held=0, route=API, now=NOW):
    """Check each snapshot independently. A copied row isn't a second invocation."""
    balance = g.statement(db, now)
    assert balance["period"] == ("one" if now == NOW else "two")
    price, quota = (0, 1) if route == LOCAL else (3, 2)
    assert balance["used_microusd"] == used * price
    assert balance["held_microusd"] == held * price
    assert balance["remaining_microusd"] == price * (1 - used - held)
    row, = balance["offers"]
    assert row["provider"] == route.provider
    assert row["cost_per_call_microusd"] == price
    assert (row["used_calls"], row["held_calls"]) == (used, held)
    assert row["remaining_calls"] == quota - used - held


LATER = NOW + 2 * MINUTE


@pytest.fixture(params=[
    pytest.param((API, False, "req", NOW), id="same-key"),
    pytest.param((API, False, "other", NOW), id="spent-budget"),
    pytest.param((API, True, "other", NOW), id="held-budget"),
    pytest.param((LOCAL, False, "other", NOW), id="spent-free-quota"),
    pytest.param((LOCAL, True, "other", NOW), id="held-free-quota"),
    pytest.param((API, False, "req", LATER), id="same-key-next-period"),
])
def missing_call(tmp_path, request):
    route, timeout, key, now = request.param
    original, backup = tmp_path / "a.sqlite", tmp_path / "b.sqlite"
    adapter = Mock(return_value=g.Result.USED, side_effect=TimeoutError if timeout else None)
    with closing(sqlite3.connect(original)) as source:
        g.initialize(source)
        quota = 1 if route == LOCAL else 2
        g.register(source, period(offer(route, remaining_calls=quota),
                                  budget_microusd=route.cost_per_call_microusd))
        if now == LATER:
            g.register(source, period(offer(API, expires=LATER + MINUTE), id="two",
                                      start=LATER, observed_at=LATER, end=LATER + MINUTE))
        digest = snapshot(source, backup)
        first = run(source, task(routes=(route,)), adapter)
        assert first["outcome"] == ("unknown" if timeout else "used")
    job = task(key, routes=(route,))
    with closing(sqlite3.connect(original.as_uri() + "?mode=ro", uri=True)) as source:
        check_usage(source, used=int(not timeout), held=int(timeout), route=route)
        assert g.pending(source) == ([("unknown", first["attempt"])] if timeout else [])
        if now == LATER:
            check_usage(source, now=LATER)
        yield source, backup, digest, job, now, adapter, first
    adapter.assert_called_once_with(first["attempt"])


@pytest.fixture
def active_call(tmp_path):
    original, backup = tmp_path / "a.sqlite", tmp_path / "b.sqlite"
    started, release = Event(), Event()

    def slow(attempt):
        started.set()
        return g.Result.USED if release.wait(timeout=6) else g.Result.UNKNOWN

    adapter = Mock(side_effect=slow)

    def submit():
        with closing(sqlite3.connect(original)) as worker:
            return run(worker, task(), adapter)

    with closing(sqlite3.connect(original)) as source:
        g.initialize(source)
        g.register(source, period(offer(API)))
        digest = snapshot(source, backup)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(submit)
            try:
                assert started.wait(timeout=3)
                check_usage(source, held=1)
                yield source, backup, digest, adapter
            finally:
                release.set()
            result = future.result(timeout=3)
        assert result["outcome"] == "used"
        adapter.assert_called_once_with(result["attempt"])
        check_usage(source, used=1)


class TestLedgerLocality:
    """Characterize raw SQLite connections without dispatching on a stale copy."""

    def test_preview_only_sees_local_history(self, missing_call):
        source, backup, digest, job, now, _, first = missing_call
        assert sha256(backup.read_bytes()).digest() == digest
        with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as copy:
            assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert g.pending(copy) == []
            a = g.estimate(source, job, approval(job), now)
            b = g.estimate(copy, job, approval(job), now)
            if job.key == first["attempt"].key:
                assert a == first and a["attempt"].period == "one"
            else:
                assert a["outcome"] == "no_route"
            assert b["outcome"] == "eligible"
            assert b["attempt"].period == ("two" if now == LATER else "one")
            check_usage(copy, route=job.routes[0], now=now)

    def test_worker_lock_does_not_span_files(self, active_call):
        source, backup, digest, _ = active_call
        job = task()
        a = g.estimate(source, job, approval(job), NOW)
        assert a["outcome"] == "reserved"
        with pytest.raises(BlockingIOError):
            g.recover(source, receipt(a["attempt"], 0))
        assert sha256(backup.read_bytes()).digest() == digest
        with closing(sqlite3.connect(backup)) as copy, g._workers(copy, recovery=True):
            assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            b = g.estimate(copy, job, approval(job), NOW)
            assert b["outcome"] == "eligible" and b["attempt"] == a["attempt"]
            # Probe the independent writer lock without submitting a second call.
            copy.execute("BEGIN IMMEDIATE")
            copy.rollback()
            check_usage(copy)

    @pytest.mark.parametrize("gate,reason", [
        ("approval", "denied"), ("permission", "no_route"), ("expiry", "no_route"),
    ])
    def test_unrelated_denial_on_normal_connection(self, tmp_path, gate, reason):
        adapter = Mock(return_value=g.Result.USED)
        with closing(sqlite3.connect(tmp_path / "normal.sqlite")) as db:
            g.initialize(db)
            g.register(db, period(offer(API, allowed=gate != "permission")))
            now = NOW + MINUTE if gate == "expiry" else NOW
            changes = dict(expires=NOW) if gate == "approval" else {}
            preview = g.estimate(db, task(), approval(task(), **changes), now)
            assert preview["outcome"] == reason
            assert run(db, task(), adapter, now, **changes) == preview
            adapter.assert_not_called()
            check_usage(db)


class TestGatewayRestore:
    """Restored balances never authorize dispatch, settlement or quota release."""

    def test_missing_file_is_not_initialized(self, tmp_path):
        path = tmp_path / "missing.sqlite"
        with pytest.raises(FileNotFoundError):
            with g.open_restore(path):
                pytest.fail("opened a missing snapshot")
        assert not path.exists()

    def test_missing_call(self, missing_call):
        _, backup, digest, job, now, adapter, first = missing_call
        with inspect_copy(backup, digest) as copy:
            assert g.pending(copy) == []
            with pytest.raises(PermissionError, match="restore"):
                g.estimate(copy, job, approval(job), now)
            with pytest.raises(PermissionError, match="restore"):
                run(copy, job, adapter, now)
            with pytest.raises(PermissionError, match="restore"):
                g.reconcile(copy, first["attempt"], g.Result.USED)
            assert copy.execute("SELECT * FROM attempts").fetchall() == []
            check_usage(copy, route=job.routes[0])
            if now == LATER:
                check_usage(copy, now=LATER)

    @pytest.mark.parametrize("state", ["reserved", "unknown"])
    def test_missing_final_result_cannot_release_hold(self, tmp_path, state):
        path = tmp_path / "b.sqlite"
        adapter = Mock(side_effect=KeyboardInterrupt if state == "reserved" else TimeoutError)
        with closing(sqlite3.connect(tmp_path / "a.sqlite")) as source:
            g.initialize(source)
            g.register(source, period(offer(API)))
            if state == "reserved":
                with pytest.raises(KeyboardInterrupt):
                    run(source, task(), adapter)
            else:
                assert run(source, task(), adapter)["outcome"] == "unknown"
            (_, attempt), = g.pending(source)
            digest = snapshot(source, path)
            if state == "reserved":
                g.recover(source, receipt(attempt))
            else:
                g.reconcile(source, attempt, g.Result.USED)
            assert g.pending(source) == []
            check_usage(source, used=1)

        adapter.side_effect = None
        adapter.return_value = g.Result.USED
        with inspect_copy(path, digest) as copy:
            assert g.pending(copy) == [(state, attempt)]
            with pytest.raises(PermissionError, match="restore"):
                if state == "reserved":
                    g.recover(copy, receipt(attempt, 0))
                else:
                    g.reconcile(copy, attempt, g.Result.UNUSED)
            for job in (task(), task("other")):
                with pytest.raises(PermissionError, match="restore"):
                    run(copy, job, adapter)
            assert g.pending(copy) == [(state, attempt)]
            check_usage(copy, held=1)
        adapter.assert_called_once_with(attempt)

    def test_restore_during_active_dispatch(self, active_call):
        source, backup, digest, adapter = active_call
        with inspect_copy(backup, digest) as copy:
            with pytest.raises(PermissionError, match="restore"):
                run(copy, task(), adapter)
            check_usage(copy)
            check_usage(source, held=1)

    def test_snapshot_after_settlement_matches_source_but_stays_read_only(self, tmp_path):
        path = tmp_path / "b.sqlite"
        adapter = Mock(return_value=g.Result.USED)
        with closing(sqlite3.connect(tmp_path / "a.sqlite")) as source:
            g.initialize(source)
            g.register(source, period(offer(API)))
            first = run(source, task(), adapter)
            assert first["outcome"] == "used"
            digest = snapshot(source, path)
            check_usage(source, used=1)
            assert run(source, task(), adapter) == first
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as raw:
                for db in (source, raw):
                    assert g.estimate(db, task(), approval(task()), NOW) == first
                    other = task("other")
                    assert g.estimate(db, other, approval(other), NOW)["outcome"] == "no_route"
            with inspect_copy(path, digest) as copy:
                assert g.statement(copy, NOW) == g.statement(source, NOW)
                assert g.pending(copy) == g.pending(source) == []
                with pytest.raises(PermissionError, match="restore"):
                    g.initialize(copy)
                with pytest.raises(PermissionError, match="restore"):
                    g.register(copy, period(offer(API, expires=LATER + MINUTE), id="two",
                                            start=LATER, observed_at=LATER, end=LATER + MINUTE))
                with pytest.raises(sqlite3.OperationalError, match="readonly"):
                    copy.execute("UPDATE attempts SET state='unused'")
                copy.rollback()
                with pytest.raises(PermissionError, match="restore"):
                    run(copy, task(), adapter)
                check_usage(copy, used=1)
            adapter.assert_called_once_with(first["attempt"])


@pytest.fixture
def children(monkeypatch):
    """Observe real launches and require that even failed children have been reaped."""
    launched = []
    spawn = worker._spawn

    def record(case, deadline):
        child = spawn(case, deadline)
        launched.append(child)
        return child

    monkeypatch.setattr(worker, "_spawn", record)
    yield launched
    for child in launched:
        assert child.returncode is not None and child.stdout.closed
        with pytest.raises(ChildProcessError):
            os.waitpid(child.pid, os.WNOHANG)


def _assert_cleaned_up(db, child):
    assert child.returncode == -signal.SIGKILL and child.stdout.closed
    with pytest.raises(ChildProcessError):
        os.waitpid(child.pid, os.WNOHANG)
    with g._workers(db, recovery=True):
        pass


class TestFixtureWatchdog:
    def test_guard_send_failure_after_ready(self, tmp_path, monkeypatch):
        launch = subprocess.Popen
        launched = []

        def record(*args, **kwargs):
            child = launch(*args, **kwargs)
            launched.append(child)
            return child

        send = Mock(side_effect=OSError("synthetic guard transfer failure"))
        monkeypatch.setattr(subprocess, "Popen", record)
        monkeypatch.setattr(worker.socket, "send_fds", send)
        replay = Mock(return_value=g.Result.USED)
        with closing(sqlite3.connect(tmp_path / "ledger.sqlite")) as db:
            g.initialize(db)
            g.register(db, period(offer(API)))
            result = run(db, task())
            child, = launched
            _assert_cleaned_up(db, child)
            send.assert_called_once_with(ANY, [b"G"], [ANY])
            assert send.call_args.args[0].fileno() == -1
            assert result["outcome"] == "unknown"
            assert g.pending(db) == [("unknown", result["attempt"])]
            assert run(db, task(), replay) == result
            assert run(db, task("other"), replay)["outcome"] == "no_route"
            replay.assert_not_called()
            check_usage(db, held=1)

    @pytest.mark.parametrize("case,exit_code", [
        (g.FixtureCase.HANG, -signal.SIGKILL),
        (g.FixtureCase.LATE, -signal.SIGKILL),
        (g.FixtureCase.CRASH, 73),
        (g.FixtureCase.MALFORMED, 0),
        (g.FixtureCase.UNKNOWN, 0),
    ])
    def test_uncertain_call_never_falls_back(self, tmp_path, children, case, exit_code):
        path = tmp_path / "held.sqlite"
        job = task(routes=(API, LOCAL))
        adapter = g.FixtureAdapter(api=case)
        with closing(sqlite3.connect(path)) as db:
            g.initialize(db)
            g.register(db, period(offer(API), offer(LOCAL)))
            start = monotonic()
            response = run(db, job, adapter)  # Replay time stays frozen.
            elapsed = monotonic() - start
            child, = children
            assert child.returncode == exit_code
            if case in (g.FixtureCase.HANG, g.FixtureCase.LATE):
                assert worker.TIMEOUT_SECONDS * 0.9 <= elapsed < 2.8
            assert response["outcome"] == "unknown"
            attempt = response["attempt"]
            assert attempt.provider == API.provider and not db.in_transaction
            assert run(db, task("another"), adapter)["outcome"] == "no_route"
        with g.open_restore(path) as copy:
            assert g.pending(copy) == [("unknown", attempt)]
            balance = g.statement(copy, NOW)
            assert (balance["used_microusd"], balance["held_microusd"]) == (0, 3)
            api, local = balance["offers"]
            assert (api["held_calls"], api["remaining_calls"]) == (1, 1)
            assert (local["used_calls"], local["remaining_calls"]) == (0, 2)
            with pytest.raises(PermissionError):
                g.reconcile(copy, attempt, g.Result.UNUSED)
        with closing(sqlite3.connect(path)) as db:
            assert run(db, job, adapter) == response
            with pytest.raises(ValueError, match="unmatched"):
                g.recover(db, receipt(attempt, 0))
            g.reconcile(db, attempt, g.Result.USED)
            changes = db.total_changes
            g.reconcile(db, attempt, g.Result.USED)
            assert db.total_changes == changes
            with pytest.raises(ValueError):
                g.reconcile(db, attempt, g.Result.UNUSED)
            assert not g.pending(db) and run(db, job, adapter)["outcome"] == "used"
            assert g.statement(db, NOW)["used_microusd"] == 3
        assert children == [child]

    def test_hung_free_call_keeps_quota(self, db, children):
        g.register(db, period(offer(LOCAL, remaining_calls=1), offer(API)))
        job = task(routes=(LOCAL, API))
        adapter = g.FixtureAdapter(local=g.FixtureCase.HANG)
        response = run(db, job, adapter)
        assert response["outcome"] == "unknown"
        local, api = g.statement(db, NOW)["offers"]
        assert (local["held_calls"], local["remaining_calls"]) == (1, 0)
        assert api["remaining_calls"] == 2 and g.statement(db, NOW)["held_microusd"] == 0
        assert run(db, task("next", (LOCAL,)), adapter)["outcome"] == "no_route"
        for _ in range(2):
            g.reconcile(db, response["attempt"], g.Result.UNUSED)
        assert run(db, job, adapter)["outcome"] == "unused"
        assert g.statement(db, NOW)["offers"][0]["remaining_calls"] == 1
        child, = children
        assert child.returncode == -signal.SIGKILL

    def test_parent_interrupt_reaps_before_crash_recovery(self, tmp_path, children, monkeypatch):
        path = tmp_path / "interrupted.sqlite"
        spawn = worker._spawn

        def interrupt_wait(case, deadline):
            child = spawn(case, deadline)
            wait = child.wait

            def interrupt(timeout=None):
                # Cleanup (including Popen.__exit__) must use the real wait.
                child.wait = wait
                # A valid-looking UNUSED alone is insufficient while the child hangs.
                assert select.select([child.stdout], [], [], timeout)[0]
                assert child.stdout.read(7) == b"unused\n" and child.poll() is None
                with closing(sqlite3.connect(path)) as other:
                    (state, attempt), = g.pending(other)
                    assert state == "reserved"
                    with pytest.raises(BlockingIOError):
                        g.recover(other, receipt(attempt, 0))
                if sys.platform == "linux":
                    handles = Path(f"/proc/{child.pid}/fd")
                    guard, = (p for p in handles.iterdir() if int(p.name) > 2)
                    assert guard.samefile(str(path) + ".workers")
                    info = (handles.parent / "fdinfo" / guard.name).read_text()
                    flags, = (line.split()[1] for line in info.splitlines()
                              if line.startswith("flags:"))
                    assert int(flags, 8) & os.O_ACCMODE == os.O_RDONLY
                raise KeyboardInterrupt

            monkeypatch.setattr(child, "wait", interrupt)
            return child

        monkeypatch.setattr(worker, "_spawn", interrupt_wait)
        with closing(sqlite3.connect(path)) as db:
            g.initialize(db)
            g.register(db, period(offer(API)))
            with pytest.raises(KeyboardInterrupt):
                run(db, task(), g.FixtureAdapter(api=g.FixtureCase.HANG))
        child, = children
        assert child.returncode == -signal.SIGKILL
        with closing(sqlite3.connect(path)) as db:
            (state, attempt), = g.pending(db)
            assert state == "reserved" and run(db, task())["outcome"] == state
            check_usage(db, held=1)
            g.recover(db, receipt(attempt))
            changes = db.total_changes
            g.recover(db, receipt(attempt))
            assert db.total_changes == changes
            check_usage(db, used=1)
        assert children == [child]

    def test_default_worker_only_after_admission(self, db, children):
        g.register(db, period(offer(API)))
        job = task()
        assert run(db, job, expires=NOW)["outcome"] == "denied"
        assert not children
        first = g.execute(db, job, approval(job), lambda: NOW)
        assert first["outcome"] == "used" and run(db, job) == first
        check_usage(db, used=1)
        child, = children
        assert child.returncode == 0 and child.args[-1] == "used"

    @pytest.mark.parametrize("seconds,expected", [(0, "used"), (5, "unused")])
    def test_only_clean_unused_allows_timely_fallback(self, db, children, seconds, expected):
        g.register(db, period(offer(LOCAL), offer(API)))
        job = task(routes=(LOCAL, API))
        ticks = iter([NOW, NOW + timedelta(seconds=seconds)])
        adapter = g.FixtureAdapter(local=g.FixtureCase.UNUSED)
        result = g.execute(db, job, approval(job), lambda: next(ticks), adapter=adapter)
        assert result["outcome"] == expected and run(db, job) == result
        assert [c.args[-1] for c in children] == (["unused", "used"] if not seconds else ["unused"])
        assert g.statement(db, NOW)["used_microusd"] == (0 if seconds else 3)

    def test_clean_exit_observed_at_deadline_is_uncertain(self, db, children, monkeypatch):
        g.register(db, period(offer(API), offer(LOCAL)))
        job = task(routes=(API, LOCAL))

        def observed_time():
            return worker.TIMEOUT_SECONDS if children and children[0].returncode == 0 else 0

        monkeypatch.setattr(worker, "monotonic", observed_time)
        response = run(db, job, g.FixtureAdapter(api=g.FixtureCase.UNUSED))
        assert response["outcome"] == "unknown"
        assert g.pending(db) == [("unknown", response["attempt"])]
        child, = children
        assert child.returncode == 0

    def test_fallback_has_its_own_watchdog(self, db, children):
        g.register(db, period(offer(LOCAL), offer(API)))
        job = task(routes=(LOCAL, API))
        adapter = g.FixtureAdapter(local=g.FixtureCase.UNUSED, api=g.FixtureCase.HANG)
        result = run(db, job, adapter)
        assert result["outcome"] == "unknown" and run(db, job, adapter) == result
        assert [c.returncode for c in children] == [0, -signal.SIGKILL]
        assert db.execute("SELECT provider,state FROM attempts ORDER BY rowid").fetchall() == [
            ("local-quote", "unused"), ("fixture-api", "unknown")]
        assert g.pending(db) == [("unknown", result["attempt"])]
        assert g.statement(db, NOW)["held_microusd"] == 3

    def test_start_failure_does_not_free_hold(self, db, children, monkeypatch):
        g.register(db, period(offer(API)))
        spawn = Mock(side_effect=OSError("synthetic launch failure"))
        monkeypatch.setattr(worker, "_spawn", spawn)
        result = run(db, task())
        assert result["outcome"] == "unknown" and run(db, task()) == result
        check_usage(db, held=1)
        spawn.assert_called_once_with(g.FixtureCase.USED, ANY)
        assert not children

    def test_no_free_form_worker_input(self, children):
        with pytest.raises(ValueError):
            g.FixtureAdapter(api="unused")
        assert not children

    def test_stdio_cannot_replace_guard(self, children):
        with worker.inherit_guard(0):
            with pytest.raises(OSError, match="stdio"):
                worker.run(g.FixtureCase.USED)
        assert not children
        assert worker.run(g.FixtureCase.USED) == "used"


def _fixture_process(entry, path, scenario):
    script = ("import runpy, sys; from pathlib import Path; "
              f"runpy.run_path(sys.argv[1])['{entry}'](Path(sys.argv[2]), sys.argv[3])")
    return [sys.executable, "-B", "-c", script, str(Path(__file__).resolve()), str(path), scenario]


def _linux_driver(entry, path, scenario):
    # Keep the session leader unreaped until timeout cleanup has targeted its group.
    with subprocess.Popen(_fixture_process(entry, path, scenario), start_new_session=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as driver:
        try:
            output, errors = driver.communicate(timeout=20)
        except BaseException:
            if driver.returncode is None:
                os.killpg(driver.pid, signal.SIGKILL)
            raise
        assert driver.returncode == 0, errors
        return output


def _stall_args(case):
    # Substitute only the final interpreter payload, before any worker imports.
    return ["-c", "import os, time; os.write(1, b'started'); time.sleep(12)", case.value]


def _dispatch_until_killed(path, scenario):
    """Park only the fixture parent at its first wait, after real worker output."""
    spawn = worker._spawn

    startup = scenario.startswith("startup-")
    if startup:
        worker._worker_args = _stall_args

    def observe(case, deadline):
        if scenario == "startup-legacy":
            child = subprocess.Popen(
                [sys.executable, "-I", "-B", *_stall_args(case)], cwd="/", env={},
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                pass_fds=(worker._dispatch.guard,), bufsize=0)
        elif scenario == "control":
            # Recreate the old descriptor boundary without changing recovery.
            with worker.inherit_guard(None):
                child = spawn(case, deadline)
        else:
            child = spawn(case, deadline)
        wait = child.wait

        def rendezvous(timeout=None):
            child.wait = wait
            assert select.select([child.stdout], [], [], 2)[0]
            assert child.stdout.read(7) == (b"started" if startup else b"unused\n")
            assert child.poll() is None
            # A malformed announcement exercises cleanup before pidfd_open.
            print("unpublished" if scenario == "unpublished" else child.pid, flush=True)
            select.select([sys.stdin], [], [], 3)  # EOF or timeout also triggers cleanup.
            raise AssertionError("fixture parent survived the rendezvous")

        child.wait = rendezvous
        return child

    worker._spawn = observe
    route = LOCAL if scenario in ("free", "startup-free") else API
    if route == LOCAL:
        # Exercise an ignored and blocked alarm inherited across exec.
        signal.signal(signal.SIGALRM, signal.SIG_IGN)
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
    with closing(sqlite3.connect(path)) as db:
        _startup_ledger(db, route)
        run(db, task(routes=(route,)), g.FixtureAdapter(g.FixtureCase.HANG, g.FixtureCase.HANG))
    raise AssertionError("fixture parent returned")


def _drain_adopted():
    """Only in the dedicated single-threaded subreaper, after parent.wait()."""
    # The optional procfs task/<tid>/children file may be absent even with pidfds.
    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid == 0:
            break

    # Failure before PID publication can leave a live child. Numeric directory
    # names are only candidates. Nobody else can reap our children in this driver.
    for name in os.listdir("/proc"):
        if not name.isdecimal() or int(name) <= 0:
            continue
        pid = int(name)
        try:
            done, _ = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            continue
        if done:
            continue
        fd = os.pidfd_open(pid)
        try:
            try:
                signal.pidfd_send_signal(fd, signal.SIGKILL)
            except ProcessLookupError:
                pass  # Exited in the meantime. Still require waitpid below.
            assert select.select([fd], [], [], 2)[0]
            reaped, _ = os.waitpid(pid, 0)
            assert reaped == pid
        finally:
            os.close(fd)


@contextmanager
def _adopt_fixture(path, scenario, entry="_dispatch_until_killed"):
    """This fresh Linux interpreter owns only the test parent and its one child."""
    import ctypes

    # PR_SET_CHILD_SUBREAPER confines adoption to this driver, never pytest or PID 1.
    if ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) != 0:
        raise RuntimeError("fixture subreaper unavailable")
    with subprocess.Popen(_fixture_process(entry, path, scenario),
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as parent:
        pidfd = None
        try:
            assert select.select([parent.stdout], [], [], 5)[0]
            pid = int(os.read(parent.stdout.fileno(), 32))
            pidfd = os.pidfd_open(pid)
            assert f"PPid:\t{parent.pid}" in Path(f"/proc/{pid}/status").read_text().splitlines()
            yield parent, pid, pidfd
        finally:
            if parent.poll() is None:
                parent.kill()
            parent.wait(timeout=2)
            if pidfd is not None:
                try:
                    if not select.select([pidfd], [], [], 0)[0]:
                        # On failure only, verify adoption before signalling the pinned child.
                        if os.waitpid(pid, os.WNOHANG) == (0, 0):
                            signal.pidfd_send_signal(pidfd, signal.SIGKILL)
                            assert select.select([pidfd], [], [], 2)[0]
                finally:
                    os.close(pidfd)
            _drain_adopted()
            with pytest.raises(ChildProcessError):
                os.waitpid(-1, os.WNOHANG)


def _check_parent_loss(path, scenario):
    route = LOCAL if scenario in ("free", "startup-free") else API
    job = task(routes=(route,))
    replay = Mock(return_value=g.Result.USED)
    with _adopt_fixture(path, scenario) as (parent, pid, pidfd), closing(
            sqlite3.connect(path, timeout=0)) as db:
        (state, attempt), = g.pending(db)
        assert state == "reserved" and attempt.provider == route.provider
        proof = receipt(attempt, 0)
        with pytest.raises(BlockingIOError):
            g.recover(db, proof)
        db.execute("BEGIN IMMEDIATE")
        db.rollback()

        parent.kill()  # Only our direct, unreaped Popen child.
        assert parent.wait(timeout=2) == -signal.SIGKILL
        lost = monotonic()
        assert not select.select([pidfd], [], [], 0)[0]
        if scenario == "cleanup":
            raise InterruptedError("synthetic driver failure")
        db.execute("BEGIN IMMEDIATE")
        db.rollback()
        if scenario == "control":
            # Probe exclusivity only. Never settle or reissue while a child lives.
            with g._workers(db, recovery=True):
                assert not select.select([pidfd], [], [], 0)[0]
        else:
            for used in (0, 1):
                with pytest.raises(BlockingIOError):
                    g.recover(db, receipt(attempt, used))
        with pytest.raises(ValueError, match="unmatched"):
            g.reconcile(db, attempt, g.Result.UNUSED)
        assert run(db, job, replay)["outcome"] == "reserved"
        assert run(db, task("other", (route,)), replay)["outcome"] == "no_route"
        check_usage(db, held=1, route=route)
        backup = path.with_suffix(".copy")
        with inspect_copy(backup, snapshot(db, backup)) as copy:
            assert g.pending(copy) == [(state, attempt)]
            check_usage(copy, held=1, route=route)
            with pytest.raises(PermissionError):
                g.recover(copy, proof)
        assert not select.select([pidfd], [], [], 0)[0]
        if scenario == "startup-legacy":
            assert not select.select([pidfd], [], [], 6.3)[0]
            with pytest.raises(BlockingIOError):
                g.recover(db, proof)
            signal.pidfd_send_signal(pidfd, signal.SIGKILL)
            expected_signal = signal.SIGKILL
        else:
            expected_signal = signal.SIGALRM
        assert select.select([pidfd], [], [], 8)[0]
        elapsed = monotonic() - lost
        assert 3 < elapsed < 8
        adopted, status = os.waitpid(pid, 0)
        assert adopted == pid and os.waitstatus_to_exitcode(status) == -expected_signal
        with pytest.raises(ChildProcessError):
            os.waitpid(-1, os.WNOHANG)

        assert g.pending(db) == [(state, attempt)]
        check_usage(db, held=1, route=route)
        assert run(db, job, replay)["outcome"] == "reserved"
        g.recover(db, receipt(attempt))
        changes = db.total_changes
        g.recover(db, receipt(attempt))
        assert db.total_changes == changes and not g.pending(db)
        with pytest.raises(ValueError, match="unmatched"):
            g.recover(db, proof)
        check_usage(db, used=1, route=route)
        assert run(db, job, replay)["outcome"] == "used"
        replay.assert_not_called()
        print(f"{elapsed:.3f}")


@pytest.mark.skipif(sys.platform != "linux" or not hasattr(os, "pidfd_open"),
                    reason="Linux subreaper and pidfd required")
@pytest.mark.parametrize("scenario", ["control", "paid", "free"])
def test_parent_sigkill(tmp_path, scenario, record_property):
    output = _linux_driver("_check_parent_loss", tmp_path / "ledger.sqlite", scenario)
    record_property("orphan_seconds_" + scenario, float(output))


def _interrupt_driver(path, scenario):
    with pytest.raises(InterruptedError, match="synthetic driver failure"):
        _check_parent_loss(path, scenario)
    with pytest.raises(ChildProcessError):
        os.waitpid(-1, os.WNOHANG)
    with closing(sqlite3.connect(path)) as db, g._workers(db, recovery=True):
        check_usage(db, held=1)


@pytest.mark.skipif(sys.platform != "linux" or not hasattr(os, "pidfd_open"),
                    reason="Linux subreaper and pidfd required")
def test_parent_sigkill_cleanup_on_error(tmp_path):
    _linux_driver("_interrupt_driver", tmp_path / "ledger.sqlite", "cleanup")


def _unpublished_driver(path, scenario):
    # Preserve the handshake error even when the optional procfs file is absent.
    read_text = Path.read_text

    def without_children(file, *args, **kwargs):
        if file.name == "children" and file.parts[:2] == ("/", "proc"):
            raise FileNotFoundError("no procfs children")
        return read_text(file, *args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Path, "read_text", without_children)
        with pytest.raises(ValueError, match="unpublished"):
            with _adopt_fixture(path, scenario):
                pytest.fail("invalid PID accepted")
    with pytest.raises(ChildProcessError):
        os.waitpid(-1, os.WNOHANG)
    with closing(sqlite3.connect(path)) as db, g._workers(db, recovery=True):
        check_usage(db, held=1)


@pytest.mark.skipif(sys.platform != "linux" or not hasattr(os, "pidfd_open"),
                    reason="Linux subreaper and pidfd required")
def test_parent_sigkill_before_pid_publication(tmp_path):
    _linux_driver("_unpublished_driver", tmp_path / "ledger.sqlite", "unpublished")


def _live_startup(path, scenario):
    route = LOCAL if scenario == "live-free" else API
    job = task(routes=(route,))
    worker._worker_args = _stall_args
    spawn = worker._spawn
    launched = []

    def observe(case, deadline):
        child = spawn(case, deadline)
        launched.append(child)
        wait = child.wait

        def inspect(timeout=None):
            child.wait = wait
            try:
                return wait(timeout)
            except subprocess.TimeoutExpired:
                os.set_blocking(child.stdout.fileno(), False)
                marker.append(child.stdout.read(7))
                raise

        child.wait = inspect
        return child

    marker = []
    worker._spawn = observe
    replay = Mock(return_value=g.Result.USED)
    with closing(sqlite3.connect(path)) as db:
        _startup_ledger(db, route)
        started = monotonic()
        result = run(db, job, g.FixtureAdapter())
        assert 0.9 <= monotonic() - started < 2.8
        child, = launched
        _assert_cleaned_up(db, child)
        assert marker == [b"started"]
        assert result["outcome"] == "unknown"
        attempt = result["attempt"]
        assert g.pending(db) == [("unknown", attempt)]
        assert run(db, job, replay) == result
        assert run(db, task("other", (route,)), replay)["outcome"] == "no_route"
        check_usage(db, held=1, route=route)
        g.reconcile(db, attempt, g.Result.USED)
        changes = db.total_changes
        g.reconcile(db, attempt, g.Result.USED)
        with pytest.raises(ValueError, match="unmatched"):
            g.reconcile(db, attempt, g.Result.UNUSED)
        with pytest.raises(ValueError, match="unmatched"):
            g.recover(db, receipt(attempt, 0))
        assert db.total_changes == changes and not g.pending(db)
        check_usage(db, used=1, route=route)
        assert run(db, job, replay)["outcome"] == "used"
        replay.assert_not_called()


def _before_ready(path, scenario):
    # Stall before the alarm and verify there is no guard to strand.
    worker._BOOTSTRAP = "import os, time; os.write(1, b'waiting'); time.sleep(12)"
    launch = subprocess.Popen
    children = []
    observed = []

    def inspect(*args, **kwargs):
        child = launch(*args, **kwargs)
        children.append(child)
        try:
            assert select.select([child.stdout], [], [], 0.8)[0]
            assert child.stdout.read(7) == b"waiting"
            handles = Path(f"/proc/{child.pid}/fd")
            observed.append({int(p.name) for p in handles.iterdir()})
            return child
        except BaseException:
            with child:
                child.kill()
            raise

    subprocess.Popen = inspect
    with path.open("wb") as guard, worker.inherit_guard(guard.fileno()):
        start = monotonic()
        assert worker.run(g.FixtureCase.USED) == "unknown"
        assert 0.9 <= monotonic() - start < 2.8
    child, = children
    assert observed == [{0, 1, 2}]
    assert child.returncode == -signal.SIGKILL and child.stdout.closed
    with pytest.raises(ChildProcessError):
        os.waitpid(child.pid, os.WNOHANG)


# Separate Linux group: pytest -k startup_watchdog
@pytest.mark.skipif(sys.platform != "linux" or not hasattr(os, "pidfd_open"),
                    reason="Linux subreaper and pidfd required")
@pytest.mark.parametrize("scenario", ["startup-legacy", "startup-paid", "startup-free",
                                      "live-paid", "live-free", "before-ready"])
def test_startup_watchdog(tmp_path, scenario, record_property):
    if scenario == "before-ready":
        _linux_driver("_before_ready", tmp_path / "guard", scenario)
        return
    live = scenario.startswith("live-")
    output = _linux_driver("_live_startup" if live else "_check_parent_loss",
                           tmp_path / "ledger.sqlite", scenario)
    if not live:
        record_property("orphan_seconds_" + scenario, float(output))


def _startup_ledger(db, route):
    g.initialize(db)
    g.register(db, period(offer(route, remaining_calls=1 if route == LOCAL else 2),
                          budget_microusd=route.cost_per_call_microusd))


def _check_startup_hold(db, route, state, attempt):
    job = task(routes=(route,))
    replay = Mock(return_value=g.Result.USED)
    assert attempt.provider == route.provider
    assert attempt.estimate_microusd == route.cost_per_call_microusd
    with g._workers(db, recovery=True):
        pass
    with pytest.raises(ValueError, match="unmatched"):
        if state == "reserved":
            g.reconcile(db, attempt, g.Result.UNUSED)
        else:
            g.recover(db, receipt(attempt, 0))
    assert g.pending(db) == [(state, attempt)]
    assert run(db, job, replay) == g._reply(state, attempt)
    assert run(db, task("other", (route,)), replay)["outcome"] == "no_route"
    check_usage(db, held=1, route=route)

    def settle(used):
        if state == "reserved":
            g.recover(db, receipt(attempt, used))
        else:
            g.reconcile(db, attempt, g.Result.USED if used else g.Result.UNUSED)

    settle(1)
    changes = db.total_changes
    settle(1)
    with pytest.raises(ValueError, match="unmatched"):
        settle(0)
    assert db.total_changes == changes and not g.pending(db)
    check_usage(db, used=1, route=route)
    assert run(db, job, replay)["outcome"] == "used"
    replay.assert_not_called()


def _probe_bootstrap(path):
    # Observe the actual recvmsg result and leave bootstrap validation intact.
    hook = f"""
import errno, fcntl
marker = {str(path.with_suffix(".marker"))!r}
guard = {str(path) + ".workers"!r}
recv, execute = socket.recv_fds, os.execv

def mark(event):
    with open(marker, "a") as stream:
        print(os.getpid(), event, file=stream)

def receive(*args):
    global received
    result = recv(*args)
    data, received, flags, _ = result
    if data == b"" and not received and not flags:
        mark("EOF")
    return result

def fail_exec(program, argv):
    mark("exec")
    fd, = received
    assert fd > 2 and os.path.samefile(fd, guard)
    assert fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
    assert os.get_inheritable(fd)
    assert program == argv[0] == sys.executable
    try:
        execute(program, [*argv, "x" * (32 * os.sysconf("SC_PAGE_SIZE"))])
    except OSError as error:
        if error.errno == errno.E2BIG:
            mark("E2BIG")
        raise

socket.recv_fds = receive
os.execv = fail_exec
"""
    boundary = "with socket.socket(fileno=0) as channel:"
    worker._BOOTSTRAP = worker._BOOTSTRAP.replace(boundary, hook + boundary)


def _record_launches():
    launch = subprocess.Popen
    children = []

    def record(*args, **kwargs):
        child = launch(*args, **kwargs)
        children.append(child)
        return child

    subprocess.Popen = record
    return children


def _park_before_guard(path, scenario):
    _probe_bootstrap(path)
    children = _record_launches()

    def park(channel, buffers, fds):
        # _spawn reaches send_fds only after consuming R.
        child, = children
        assert buffers == [b"G"] and fds == [worker._dispatch.guard]
        assert os.path.samefile(fds[0], str(path) + ".workers")
        assert child.poll() is None
        print(child.pid, flush=True)
        select.select([sys.stdin], [], [], 4)
        pytest.fail("parent survived guard rendezvous")

    worker.socket.send_fds = park
    route = LOCAL if scenario == "free" else API
    with closing(sqlite3.connect(path)) as db:
        _startup_ledger(db, route)
        run(db, task(routes=(route,)), g.FixtureAdapter())
    pytest.fail("guard rendezvous missed")


def _guard_eof(path, scenario):
    route = LOCAL if scenario == "free" else API
    with _adopt_fixture(path, scenario, "_park_before_guard") as (parent, pid, pidfd), closing(
            sqlite3.connect(path, timeout=0)) as db:
        (state, attempt), = g.pending(db)
        assert state == "reserved"
        with pytest.raises(BlockingIOError):
            g.recover(db, receipt(attempt, 0))
        handles = Path(f"/proc/{pid}/fd")
        assert {p.name for p in handles.iterdir()} == {"0", "1", "2"}
        assert not select.select([pidfd], [], [], 0)[0]
        start = monotonic()
        parent.kill()
        assert parent.wait(timeout=2) == -signal.SIGKILL
        assert select.select([pidfd], [], [], 2)[0]
        assert monotonic() - start < 3
        adopted, status = os.waitpid(pid, 0)
        assert adopted == pid and os.waitstatus_to_exitcode(status) == 1
        assert path.with_suffix(".marker").read_text().splitlines() == [f"{pid} EOF"]
        with pytest.raises(ChildProcessError):
            os.waitpid(-1, os.WNOHANG)
        _check_startup_hold(db, route, state, attempt)


def _exec_failure(path, scenario):
    _probe_bootstrap(path)
    route = LOCAL if scenario == "free" else API
    children = _record_launches()
    results = []

    def adapter(attempt):
        result = g.FixtureAdapter()(attempt)
        results.append(result)
        return result

    with closing(sqlite3.connect(path)) as db:
        _startup_ledger(db, route)
        response = run(db, task(routes=(route,)), adapter)
        assert results == [g.Result.UNKNOWN] and response["outcome"] == "unknown"
        child, = children
        assert path.with_suffix(".marker").read_text().splitlines() == [
            f"{child.pid} exec", f"{child.pid} E2BIG"]
        assert child.returncode == 1 and child.stdout.closed
        with pytest.raises(ChildProcessError):
            os.waitpid(-1, os.WNOHANG)
        _check_startup_hold(db, route, "unknown", response["attempt"])


@pytest.mark.skipif(sys.platform != "linux" or not hasattr(os, "pidfd_open"),
                    reason="Linux subreaper and pidfd required")
@pytest.mark.parametrize("scenario", ["paid", "free"])
def test_startup_watchdog_guard_eof(tmp_path, scenario):
    _linux_driver("_guard_eof", tmp_path / "ledger.sqlite", scenario)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux exec argument limit")
@pytest.mark.parametrize("scenario", ["paid", "free"])
def test_startup_watchdog_exec_failure(tmp_path, scenario):
    _linux_driver("_exec_failure", tmp_path / "ledger.sqlite", scenario)
