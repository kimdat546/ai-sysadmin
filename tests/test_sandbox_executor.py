"""No sbx, network, token or host environment. Fixtures survive child process death."""
from contextlib import ExitStack, closing
from dataclasses import replace
import json
import multiprocessing
import os
import subprocess
import sys
import time

import pytest

from app import placement_priority as pp
from app import sandbox_executor as ex
from app.sandbox_driver import COMMAND, FakeDriver, LockedSbx, REPO
from app.sandbox_ledger import Denied, JOB, Ledger, fingerprint, make_plan


def proposal(**changes):
    return make_plan(**(dict(job=JOB, commit="a" * 40, ram_mb=4000, minutes=30, cap=150_000,
                             expires_at=int(time.time()) + 600) | changes))


def approved(ledger, **changes):
    h = ledger.save(proposal(**changes))
    ledger.approve(h)
    return h


@pytest.fixture
def env(tmp_path):
    with ExitStack() as s:
        ledger = s.enter_context(closing(Ledger(tmp_path, total=300_000)))
        factory = lambda case="success": s.enter_context(closing(FakeDriver(tmp_path / "fake.sqlite", case)))
        yield ledger, factory


@pytest.mark.parametrize("case,outcome,code,settled", [
    ("success", "success", 0, True), ("job_failed", "job_failed", 1, True),
    ("timeout", "timeout", 124, True), ("interrupt", "interrupted", 130, True),
    ("create_uncertain", "create_failed", 6, True), ("too_much_output", "output_limit", 5, True),
    ("stop_failed", "stop_unconfirmed", 7, False), ("unknown_state", "stop_unconfirmed", 7, False),
])
def test_paths(env, case, outcome, code, settled):
    ledger, factory = env
    digest = approved(ledger)
    driver = factory(case)
    result = ex.execute(ledger, driver, digest)
    assert (result["outcome"], result["exit_code"], result["stop_confirmed"]) == (outcome, code, settled)
    assert result["held_microusd"] == (0 if settled else 150_000)
    assert ledger.run(digest)["state"] == ("settled" if settled else "unknown")
    if settled:
        assert result["actual_estimate_microusd"] > 0
        assert driver.receipt(ledger.run(digest)["intent"]).state == "stopped"
    else:
        assert result["actual_estimate_microusd"] is None
        assert result["manual_stop"] == "sbx --cloud stop " + ledger.run(digest)["sid"]
        done = ex.reconcile(ledger, factory(), digest)
        assert done["stop_confirmed"] and done["held_microusd"] == 0
        assert ex.reconcile(ledger, factory(), digest) == done


@pytest.mark.parametrize("changes", [dict(job="custom"), dict(commit="a"*39), dict(commit="b"*41),
    dict(commit="x"*40), dict(commit="HEAD"), dict(minutes=61), dict(minutes=0),
    dict(ram_mb=50000), dict(cap=139999)])
def test_policy_rejects(changes):
    with pytest.raises(Denied):
        proposal(**changes)


def test_same_rate_and_size_as_advice():
    p = proposal()
    e = pp._docker(pp.Work(ram_mb=p["ram_mb"], minutes=p["max_minutes"]))["estimate"]
    assert p["size"] == e["size"] == "medium"
    assert p["estimate_microusd"] == int(pp.Decimal(e["credit_usd"]) * 10**6) == 140_000
    assert fingerprint(p) == fingerprint(dict(reversed(p.items())))


def test_explicit_single_use(env):
    ledger, factory = env
    digest = ledger.save(proposal())
    d = factory()
    with pytest.raises(Denied, match="explicit_unused"):
        ex.execute(ledger, d, digest)
    ledger.approve(digest)
    ex.execute(ledger, d, digest)
    with pytest.raises(Denied, match="explicit_unused"):
        ex.execute(ledger, d, digest)
    with pytest.raises(Denied, match="approval_not_available"):
        ledger.approve(digest)
    assert d.db.execute("SELECT COUNT(*) FROM fake_resources").fetchone() == (1,)


@pytest.mark.parametrize("field,value", [("commit", "b"*40), ("cap_microusd", 200000),
    ("max_minutes", 1), ("size", "xl"), ("argv", ["different"]), ("expires_at", 10**11)])
def test_tamper_denied_before_create(env, field, value):
    ledger, factory = env
    h = approved(ledger)
    p = ledger.read(h) | {field: value}
    ledger.db.execute("UPDATE plans SET data=? WHERE hash=?", (json.dumps(p), h))
    d = factory()
    with pytest.raises(Denied):
        ex.execute(ledger, d, h)
    assert ledger.run(h) is None and d.db.execute("SELECT COUNT(*) FROM fake_resources").fetchone() == (0,)


def test_expiry_after_approval_and_before(env, monkeypatch):
    ledger, factory = env
    h = approved(ledger)
    p = ledger.read(h)
    monkeypatch.setattr(time, "time", lambda: p["expires_at"])
    with pytest.raises(Denied, match="expired"):
        ex.execute(ledger, factory(), h)
    h2 = ledger.save(proposal(expires_at=p["expires_at"]))
    with pytest.raises(Denied, match="expired"):
        ledger.approve(h2)


def test_spec_and_intent_before_create(env, monkeypatch, capsys):
    ledger, factory = env
    digest = approved(ledger)
    d = factory()
    create = d.create
    def check_create(intent, size, ttl, *, on_timeout):
        row = ledger.run(digest)
        assert (row["state"], row["intent"], row["hold"]) == ("intent", intent, 150000)
        assert (size, ttl, on_timeout) == ("medium", 1800, "stop")
        return create(intent, size, ttl, on_timeout=on_timeout)
    monkeypatch.setattr(d, "create", check_create)
    monkeypatch.setenv("SIMULATED_SECRET", "synthetic-sensitive-string")
    def check_run(sid, spec, output):
        assert ledger.run(digest)["sid"] == sid
        assert spec.repository == REPO and spec.commit == "a"*40
        assert spec.argv == COMMAND and spec.env == ()
        output(b"synthetic-sensitive-string")
        return 0
    monkeypatch.setattr(d, "run", check_run)
    result = ex.execute(ledger, d, digest)
    assert result["exit_code"] == 0
    assert "synthetic-sensitive-string" not in str(result) + capsys.readouterr().out + str(tuple(ledger.run(digest)))


def test_unknown_creation_no_id_never_stops_a_stranger(env, monkeypatch):
    ledger, factory = env
    d = factory()
    h = approved(ledger)
    other = d.create("b"*32, "small", 60, on_timeout="stop")
    monkeypatch.setattr(d, "create", lambda *a, **kw: (_ for _ in ()).throw(OSError("secret detail")))
    monkeypatch.setattr(d, "receipt", lambda intent: other)
    for fn in (ex.execute, ex.reconcile):
        result = fn(ledger, d, h)
        assert result["exit_code"] == 7 and result["manual_stop"] is None
        assert result["held_microusd"] == 150000 and "secret detail" not in str(result)
        assert d.inspect(other.sandbox_id).state == "running"


def test_readback_verifies_exact_id_and_owner(env, monkeypatch):
    ledger, factory = env
    h, d = approved(ledger), factory()
    inspect = d.inspect
    monkeypatch.setattr(d, "inspect", lambda sid: replace(inspect(sid), sandbox_id="sbx_fixture_other"))
    assert ex.execute(ledger, d, h)["exit_code"] == 7
    monkeypatch.setattr(d, "inspect", lambda sid: replace(inspect(sid), intent="wrong-owner"))
    assert ex.reconcile(ledger, d, h)["exit_code"] == 7


def test_locked_driver_before_approval_or_state(env):
    ledger, _ = env
    h = approved(ledger)
    with pytest.raises(Denied, match="locked"):
        ex.execute(ledger, LockedSbx(), h)
    assert ledger.run(h) is None
    for method in ("create", "receipt", "run", "inspect", "stop"):
        with pytest.raises(PermissionError, match="locked"):
            getattr(LockedSbx(), method)()


def test_watchdog_enforced_even_if_callback_never_checks_deadline():
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        with ex.bounded(.04):
            time.sleep(2)
    assert time.monotonic() - start < 1


def test_includes_startup_shutdown_not_just_exec(env, monkeypatch):
    ledger, factory = env
    d, h = factory(), approved(ledger)
    elapsed = [0]
    def advance(event):
        if event == "create_sent":
            elapsed[0] += 11
        elif event == "job_returned":
            elapsed[0] += 2
        elif event == "verified":
            elapsed[0] += 3
    wall = time.time_ns()
    monkeypatch.setattr(time, "time_ns", lambda: wall + elapsed[0] * 10**9)
    monkeypatch.setattr(time, "monotonic_ns", lambda: elapsed[0] * 10**9)
    r = ex.execute(ledger, d, h, checkpoint=advance)
    assert r["elapsed_seconds"] == 16 and r["actual_estimate_microusd"] == 1245


def test_actual_overrun_never_clamped_to_hold(env, monkeypatch):
    ledger, factory = env
    h = approved(ledger)
    d = factory("unknown_state")
    assert ex.execute(ledger, d, h)["held_microusd"] == 150000
    start = ledger.run(h)["started_ns"]
    monkeypatch.setattr(time, "time_ns", lambda: start + 7200 * 10**9)
    r = ex.reconcile(ledger, factory(), h)
    assert r["actual_estimate_microusd"] == 560000
    assert r["outcome"] == "cap_overrun" and r["exit_code"] == 8
    with pytest.raises(Denied, match="total_budget"):
        ex.execute(ledger, factory(), approved(ledger))


@pytest.mark.parametrize("stage", ["intent", "create_sent", "created", "running", "job_returned",
                                     "stopping", "stop_sent", "verified", "settled"])
def test_recover_after_real_process_death(tmp_path, stage):
    with closing(Ledger(tmp_path, total=150000)) as ledger:
        h = approved(ledger)
    # Use a fresh interpreter (no inherited locks/connections); os._exit skips finally.
    dead = subprocess.run([sys.executable, "-c", """
import os,sys
from pathlib import Path
from app.sandbox_executor import execute
from app.sandbox_ledger import Ledger
from app.sandbox_driver import FakeDriver
p=Path(sys.argv[1])
execute(Ledger(p),FakeDriver(p/'fake.sqlite'),sys.argv[2],
        checkpoint=lambda s: os._exit(82) if s==sys.argv[3] else None)
""", str(tmp_path), h, stage], timeout=15, check=False)
    assert dead.returncode == 82
    with closing(Ledger(tmp_path)) as ledger, closing(FakeDriver(tmp_path / "fake.sqlite")) as d:
        r = ex.reconcile(ledger, d, h)
        count = d.db.execute("SELECT COUNT(*) FROM fake_resources").fetchone()[0]
        if stage == "intent":
            assert count == 0 and r["exit_code"] == 7 and r["held_microusd"] == 150000
        else:
            assert count == 1 and r["stop_confirmed"] and r["held_microusd"] == 0
            assert d.receipt(ledger.run(h)["intent"]).state == "stopped"
        assert ex.reconcile(ledger, d, h) == r


def _concurrent(path, digest, entered, release, queue):
    try:
        with closing(Ledger(path)) as ledger, closing(FakeDriver(path / "fake.sqlite")) as d:
            def gate(s):
                if s == "created":
                    entered.set()
                    assert release.wait(15)
            queue.put(ex.execute(ledger, d, digest, checkpoint=gate)["outcome"])
    except Denied as e:
        queue.put(str(e))


@pytest.mark.parametrize("same_plan", [True, False])
def test_two_processes_and_no_reconciliation_race(tmp_path, same_plan):
    ctx = multiprocessing.get_context("spawn")
    with closing(Ledger(tmp_path, total=150_000)) as ledger:
        h = approved(ledger)
        h2 = h if same_plan else approved(ledger)
    entered, release, q = ctx.Event(), ctx.Event(), ctx.Queue()
    a = ctx.Process(target=_concurrent, args=(tmp_path, h, entered, release, q))
    b = ctx.Process(target=_concurrent, args=(tmp_path, h2, entered, release, q))
    a.start()
    try:
        assert entered.wait(12)
        b.start()
        b.join(12)
        assert b.exitcode == 0
        assert q.get(timeout=2) == ("explicit_unused_approval_required" if same_plan else "total_budget_exceeded")
        with closing(Ledger(tmp_path)) as ledger, closing(FakeDriver(tmp_path / "fake.sqlite")) as d:
            with pytest.raises(Denied, match="active"):
                ex.reconcile(ledger, d, h)
    finally:
        release.set()
        a.join(12)
    assert a.exitcode == 0 and q.get(timeout=2) == "success"


def test_cli_locked_and_fixed_budget(tmp_path,capsys):
    args = ["--dir", str(tmp_path)]
    assert ex.main(args + ["init","--total-cap-microusd","150000"]) == 0
    assert ex.main(args + ["init","--total-cap-microusd","150001"]) == 2
    assert ex.main(args + ["run","--digest","a"*64]) == 2
    assert "sbx_driver_locked" in capsys.readouterr().out


@pytest.mark.parametrize("data", ["{bad", "[]", "{}", '{"nonce":"x"}'])
def test_corrupt_plan_refused(env, data):
    ledger, factory = env
    h = approved(ledger)
    ledger.db.execute("UPDATE plans SET data=? WHERE hash=?", (data, h))
    with pytest.raises(Denied, match="mismatch"):
        ex.execute(ledger, factory(), h)
    assert ledger.run(h) is None


def test_stop_even_if_final_ledger_write_fails(env):
    ledger, factory = env
    d, h = factory(), approved(ledger)
    ledger.db.execute("""CREATE TRIGGER bad_disk BEFORE UPDATE OF outcome ON runs
                         BEGIN SELECT RAISE(FAIL,'fixture disk failure'); END""")
    result = ex.execute(ledger, d, h)
    assert result["exit_code"] == 7 and result["held_microusd"] == 150000
    assert d.receipt(ledger.run(h)["intent"]).state == "stopped"
    ledger.db.execute("DROP TRIGGER bad_disk")
    assert ex.reconcile(ledger, d, h)["held_microusd"] == 0


def test_cleanup_interrupted_is_recoverable(env):
    ledger, factory = env
    d, h = factory(), approved(ledger)
    def cut(stage):
        if stage == "stopping":
            raise KeyboardInterrupt
    assert ex.execute(ledger, d, h, checkpoint=cut)["exit_code"] == 7
    assert d.receipt(ledger.run(h)["intent"]).state == "stopped"
    assert ex.reconcile(ledger, d, h)["held_microusd"] == 0


def test_reject_links_and_private_permissions(tmp_path):
    with closing(FakeDriver(tmp_path / "original")):
        assert (tmp_path / "original").stat().st_mode & 0o777 == 0o600
    (tmp_path / "symlink").symlink_to(tmp_path / "original")
    with pytest.raises(OSError):
        FakeDriver(tmp_path / "symlink")
    os.link(tmp_path / "original", tmp_path / "hardlink")
    with pytest.raises(ValueError):
        FakeDriver(tmp_path / "hardlink")


def test_waits_for_stopped_not_stop_ack(env, monkeypatch):
    ledger, factory = env
    d, h = factory(), approved(ledger)
    inspect = d.inspect
    calls = []
    def delayed(sid):
        calls.append(sid)
        receipt = inspect(sid)
        return replace(receipt, state="stopping") if len(calls) == 1 else receipt
    monkeypatch.setattr(d, "inspect", delayed)
    result = ex.execute(ledger, d, h)
    assert result["outcome"] == "success" and len(calls) == 2 and calls[0] == calls[1]


def test_hung_job_real_clock_triggers_cleanup(env, monkeypatch):
    ledger, factory = env
    h, d = approved(ledger), factory()
    real_bound = ex.bounded
    # Scale only the 30-minute work deadline; exercise the real signal watchdog.
    monkeypatch.setattr(ex, "bounded", lambda sec: real_bound(.04 if sec > 60 else sec))
    monkeypatch.setattr(d, "run", lambda *args: time.sleep(2))
    r = ex.execute(ledger, d, h)
    assert r["outcome"] == "timeout" and r["stop_confirmed"] and r["held_microusd"] == 0


def test_absent_receipt_keeps_hold_and_never_creates_again(env, monkeypatch):
    ledger, factory = env
    d, h = factory(), approved(ledger)
    calls = []
    def lost_reply(*args, **kw):
        calls.append("create")
        raise OSError
    monkeypatch.setattr(d, "create", lost_reply)
    assert ex.execute(ledger, d, h)["manual_stop"] is None
    assert ex.reconcile(ledger, d, h)["held_microusd"] == 150000
    assert calls == ["create"]
