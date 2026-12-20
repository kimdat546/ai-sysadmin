"""Public fixed-price simulation, including races against durable reservations."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
from threading import Barrier, Event
from unittest.mock import Mock

import pytest

from app import consult, drill, gateway as g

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
    import subprocess
    import sys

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
