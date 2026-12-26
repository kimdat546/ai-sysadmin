"""SYS-019: approved, budgeted workloads; explicit real runs require an owner-approved plan."""
import argparse
from contextlib import closing, contextmanager
import json
from pathlib import Path
import os
import pwd
import re
import sys
import signal
import sqlite3
import threading
import time

from app.placement_priority import docker_credit_microusd
from app.sandbox_driver import BRANCHES, FakeDriver, LockedSbx, Receipt, Spec, SCENARIOS, Driver
from app.sandbox_ledger import Denied, JOB, Ledger, make_plan
from app.sandbox_sbx import DriverFailure, SbxDriver, SbxOutputLimit, UntrustedCommit

OUTPUT_LIMIT = 64 * 1024
CLEANUP_SECONDS = 5
TRIAL_CAP = 870_000
EXIT = {"success": 0, "job_failed": 1, "timeout": 124, "interrupted": 130,
        "commit_not_on_approved_branch": 9, "output_limit": 5, "create_failed": 6, "driver_failed": 6, "cap_overrun": 8,
        "stop_unconfirmed": 7, "clock_unconfirmed": 7, "owner_attested_stopped": 0}
SID = re.compile(r"sbx_[a-zA-Z0-9_]{1,64}\Z")


class TooMuchOutput(Exception):
    pass


@contextmanager
def bounded(seconds):
    """Local watchdog independent of driver callbacks; Unix CLI main thread only."""
    if seconds <= 0:
        raise TimeoutError
    if threading.current_thread() is not threading.main_thread() or signal.getitimer(signal.ITIMER_REAL) != (0, 0):
        raise Denied("exclusive_main_thread_watchdog_required")
    def alarm(*_):
        raise TimeoutError
    old = signal.signal(signal.SIGALRM, alarm)
    limit = time.monotonic() + seconds
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        yield
        if time.monotonic() >= limit:
            raise TimeoutError
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def owned(receipt, intent, sid=None):
    return (isinstance(receipt, Receipt) and receipt.intent == intent and
            isinstance(receipt.sandbox_id, str) and SID.fullmatch(receipt.sandbox_id)
            and (sid is None or sid == receipt.sandbox_id))


def remember(ledger, h, row, receipt):
    if not owned(receipt, row["intent"], row["sid"]):
        raise Denied("ownership_not_proved")
    ledger.db.execute("UPDATE runs SET sid=?,state='created' WHERE hash=? AND sid IS NULL",
                      (receipt.sandbox_id, h))
    return receipt.sandbox_id


def report(row, mode="fixture"):
    code = (row["outcome"] if row["state"] in ("settled", "owner_settled") else
            "clock_unconfirmed" if row["state"] == "clock_unknown" else "stop_unconfirmed")
    result = dict(mode=mode, outcome=code, stop_confirmed=row["state"] in ("settled", "clock_unknown"),
                  held_microusd=row["hold"], elapsed_seconds=row["seconds"],
                  actual_estimate_microusd=row["actual"], exit_code=EXIT[code])
    if mode == "real":
        result["recorded_work_outcome"] = row["outcome"]
    if row["state"] == "owner_settled":
        result["settlement_source"] = "owner-manual"
        result["stop_confirmed"] = False
        result["owner_attested_stopped"] = True
    if code == "stop_unconfirmed":
        result["action"] = "Kiểm tra đúng ID, dừng thủ công nếu còn chạy rồi chạy reconcile; giữ nguyên khoản giữ."
        # This is a MANUAL hint, not a command executed by this module.
        result["manual_stop"] = ("sbx --cloud stop " + row["sid"] if row["sid"] else None)
        if mode == "fixture":
            result["manual_stop_note"] = "ID giả lập; không chạy lệnh này trên Mac."
        if not row["sid"]:
            result["action"] = "Chưa xác minh ID; đối chiếu biên nhận trước, không dừng theo tên."
    return result


def finish(ledger, driver, h, plan, *, monotonic_start=None, checkpoint=lambda _: None):
    """Even a failed stop requires readback. Keep the full hold unless proved."""
    row = ledger.run(h)
    if row["state"] in ("settled", "owner_settled"):
        return report(row, ledger.mode)
    sid = row["sid"]
    if not sid:
        try:
            with bounded(CLEANUP_SECONDS):
                r = driver.receipt(row["intent"])
            sid = remember(ledger, h, row, r)
        except (Exception, KeyboardInterrupt):
            ledger.db.execute("UPDATE runs SET state='unknown' WHERE hash=?", (h,))
            return report(ledger.run(h), ledger.mode)
    ledger.db.execute("UPDATE runs SET state='stopping' WHERE hash=?", (h,))
    checkpoint("stopping")
    try:
        with bounded(CLEANUP_SECONDS):
            driver.stop(sid)
    except (Exception, KeyboardInterrupt):
        pass  # accepted request or reply may have been lost; inspect is authoritative
    checkpoint("stop_sent")
    try:
        with bounded(CLEANUP_SECONDS):
            r = driver.inspect(sid)
            while owned(r, row["intent"], sid) and r.state == "stopping":
                time.sleep(0.1)
                r = driver.inspect(sid)
        stopped = owned(r, row["intent"], sid) and r.state == "stopped"
    except (Exception, KeyboardInterrupt):
        stopped = False
    if not stopped:
        ledger.db.execute("UPDATE runs SET state='unknown' WHERE hash=?", (h,))
        return report(ledger.run(h), ledger.mode)
    checkpoint("verified")
    wall = time.time_ns() - row["started_ns"]
    if wall < 0 and monotonic_start is None:
        ledger.db.execute("UPDATE runs SET state='clock_unknown' WHERE hash=?", (h,))
        return report(ledger.run(h), ledger.mode)
    elapsed_ns = max(wall, time.monotonic_ns() - monotonic_start if monotonic_start is not None else 0)
    seconds = (elapsed_ns + 999_999_999) // 1_000_000_000
    cost = docker_credit_microusd(plan["vcpus"], seconds)
    outcome = "cap_overrun" if cost > row["hold"] else row["outcome"]
    ledger.db.execute("UPDATE runs SET state='settled',hold=0,seconds=?,actual=?,outcome=? WHERE hash=?",
                      (seconds, cost, outcome, h))
    checkpoint("settled")
    return report(ledger.run(h), ledger.mode)


def execute(ledger: Ledger, driver: Driver, digest: str, *, checkpoint=lambda _: None):
    if isinstance(driver, LockedSbx):
        raise Denied("sbx_driver_locked")
    if (ledger.mode == "real") != isinstance(driver, SbxDriver):
        raise Denied("ledger_driver_mode_mismatch")
    with ledger.ownership_lock(recovery=False):
        # Fail closed before consuming approval if watchdog cannot be installed.
        with bounded(1):
            pass
        mono = time.monotonic_ns()
        plan = ledger.reserve(digest)
        outcome = "create_failed"
        received = 0
        r = None
        row = ledger.run(digest)

        def output(chunk):
            nonlocal received
            if type(chunk) is not bytes or len(chunk) > OUTPUT_LIMIT - received:
                raise TooMuchOutput
            received += len(chunk)

        try:
            checkpoint("intent")
            ttl = plan["max_minutes"] * 60
            # The plan includes creation, work, an ownership lookup if necessary,
            # stop and readback. Reserve three cleanup call budgets and rounding.
            with bounded(ttl - 3 * CLEANUP_SECONDS - 1 - (time.monotonic_ns() - mono) / 1e9):
                r = driver.create(row["intent"], plan["size"], ttl, on_timeout="stop")
                checkpoint("create_sent")
                sid = remember(ledger, digest, row, r)
                checkpoint("created")
                outcome = "driver_failed"
                if r.state != "running":
                    raise Denied("not_running")
                ledger.db.execute("UPDATE runs SET state='running' WHERE hash=?", (digest,))
                checkpoint("running")
                rc = driver.run(sid, Spec(plan["repository"], plan["commit"], branch=plan.get("branch", "feat/e480-pilot")), output)
                outcome = "success" if type(rc) is int and rc == 0 else "job_failed"
                checkpoint("job_returned")
        except UntrustedCommit:
            outcome = "commit_not_on_approved_branch"
        except TimeoutError:
            outcome = "timeout"
        except KeyboardInterrupt:
            outcome = "interrupted"
        except (TooMuchOutput, SbxOutputLimit):
            outcome = "output_limit"
        except Exception:
            pass  # never render provider-supplied output, sandbox identifiers or secrets in errors
        finally:
            try:
                ledger.db.execute("UPDATE runs SET outcome=? WHERE hash=?", (outcome, digest))
                result = finish(ledger, driver, digest, plan, monotonic_start=mono, checkpoint=checkpoint)
            except (sqlite3.Error, OSError, KeyboardInterrupt):
                # A local storage error / second Ctrl-C must not skip provider cleanup.
                # Retain the durable reservation; never settle if bookkeeping failed.
                sid = None
                try:
                    if not owned(r, row["intent"]):
                        with bounded(CLEANUP_SECONDS):
                            r = driver.receipt(row["intent"])
                    if owned(r, row["intent"]):
                        sid = r.sandbox_id
                        try:
                            with bounded(CLEANUP_SECONDS):
                                driver.stop(sid)
                        finally:
                            with bounded(CLEANUP_SECONDS):
                                driver.inspect(sid)
                except (Exception, KeyboardInterrupt):
                    pass
                result = report(dict(row) | {"sid": sid, "state": "unknown"}, ledger.mode)
        if isinstance(driver, SbxDriver):
            # Record only bounded pytest bytes (not pip, Git or provider output).
            # Do this AFTER stopping: a storage failure must not bypass cleanup.
            try:
                ledger.db.execute("INSERT INTO evidence VALUES(?,?,?)",
                                  (digest, bytes(driver.pytest_output), json.dumps(driver.schemas)))
                result["evidence_digest"] = digest
                result["response_schema"] = driver.schemas
            except sqlite3.Error:
                result["evidence_error"] = "write_failed"
                if not result["exit_code"]:
                    result["exit_code"] = 10
        return result


def reconcile(ledger, driver, digest):
    if isinstance(driver, LockedSbx):
        raise Denied("sbx_driver_locked")
    if (ledger.mode == "real") != isinstance(driver, SbxDriver):
        raise Denied("ledger_driver_mode_mismatch")
    with ledger.ownership_lock(recovery=True):
        plan = ledger.read(digest)
        row = ledger.run(digest)
        if not row:
            raise Denied("no_run_to_reconcile")
        result = finish(ledger, driver, digest, plan)
        if isinstance(driver, SbxDriver) and driver.schemas:
            ledger.db.execute("INSERT INTO evidence VALUES(?,?,?) ON CONFLICT(hash) DO UPDATE SET "
                              "schemas=json_patch(evidence.schemas,excluded.schemas)",
                              (digest, b"", json.dumps(driver.schemas)))
            result["response_schema"] = driver.schemas
        return result


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--dir", type=Path)
    p.add_argument("--mode", choices=("fixture","real"), default="fixture")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("pending")
    sub.add_parser("evidence").add_argument("--digest", required=True)
    attest = sub.add_parser("attest-stopped")
    attest.add_argument("--digest", required=True)
    attest.add_argument("--seconds", required=True, type=int)
    attest.add_argument("--confirm-owner-stopped", action="store_true")
    sub.add_parser("init").add_argument("--total-cap-microusd", required=True, type=int)
    plan = sub.add_parser("plan")
    plan.add_argument("--job", choices=[JOB], required=True)
    plan.add_argument("--branch", choices=BRANCHES)
    plan.add_argument("--commit", required=True)
    plan.add_argument("--ram-mb", type=int, required=True)
    plan.add_argument("--minutes", type=int, required=True)
    plan.add_argument("--cap-microusd", type=int, required=True)
    plan.add_argument("--expires-in", type=int, required=True, metavar="SECONDS")
    for name in ("approve", "run", "reconcile"):
        cmd = sub.add_parser(name, allow_abbrev=False)
        cmd.add_argument("--digest", required=True)
        if name != "approve":
            cmd.add_argument("--confirm-real", action="store_true")
            cmd.add_argument("--sbx", type=Path)
            cmd.add_argument("--owner-home", type=Path)
            cmd.add_argument("--fixture", choices=SCENARIOS, help="simulator, never executes sbx")
    return p


def real_directory(home, platform):
    if platform not in ("darwin", "linux"):
        raise Denied("platform_unsupported")
    base = "Library/Application Support" if platform == "darwin" else ".local/state"
    directory = home / base / "ai-sysadmin"
    if directory.resolve() != directory:
        raise Denied("real_ledger_path_redirected")
    return directory


def main(argv=None, *, account_home=None):
    """account_home is a test seam only, never an environment or CLI setting."""
    a = parser().parse_args(argv)
    try:
        driver = None
        directory = a.dir or Path(".local/sandbox-executor")
        if a.mode == "real":
            if a.dir is not None:
                raise Denied("real_ledger_directory_fixed")
            home = (Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
                    if account_home is None else Path(account_home))
            directory = real_directory(home, sys.platform)
            if a.command in ("run", "reconcile"):
                if not a.confirm_real or a.fixture or a.sbx is None or a.owner_home != home:
                    raise Denied("explicit_real_flags_required")
                driver = SbxDriver(a.sbx, a.owner_home)
            if a.command == "init" and a.total_cap_microusd > TRIAL_CAP:
                raise Denied("real_trial_budget_exceeded")
        elif a.command in ("run", "reconcile"):
            if a.confirm_real or a.sbx is not None or a.owner_home is not None or not a.fixture:
                raise Denied("sbx_driver_locked")
        elif a.command == "evidence" or (a.command == "plan" and a.branch is not None):
            raise Denied("real_mode_required")
        with closing(Ledger(directory, total=getattr(a, "total_cap_microusd", None), mode=a.mode)) as ledger:
            if a.command == "init":
                result = {"mode": a.mode, "total_cap_microusd": a.total_cap_microusd}
            elif a.command == "evidence":
                ledger.read(a.digest)
                row = ledger.db.execute("SELECT pytest_output,schemas FROM evidence WHERE hash=?", (a.digest,)).fetchone()
                if not row:
                    raise Denied("no_evidence")
                result = {"pytest_output": bytes(row[0]).decode("utf-8", "replace"),
                          "response_schema": json.loads(row[1])}
            elif a.command == "pending":
                result = {"mode": a.mode, "pending": [dict(r) for r in ledger.db.execute(
                    "SELECT hash AS digest,state,hold AS held_microusd FROM runs WHERE state NOT IN ('settled','owner_settled') ORDER BY hash")]}
            elif a.command == "attest-stopped":
                result = report(ledger.attest_stopped(a.digest, a.seconds,
                                                      confirm=a.confirm_owner_stopped), a.mode)
            elif a.command == "plan":
                if not 1 <= a.expires_in <= 3600:
                    raise Denied("invalid_approval_window")
                plan = make_plan(a.job, a.commit, a.ram_mb, a.minutes, a.cap_microusd,
                                 int(time.time()) + a.expires_in, mode=a.mode, branch=a.branch)
                result = {"plan": plan, "digest": ledger.save(plan), "execution_authorized": False}
            elif a.command == "approve":
                ledger.approve(a.digest)
                result = {"mode": a.mode, "approval": "one_use", "digest": a.digest}
            elif driver is not None:
                if a.command == "run" and ledger.db.execute(
                        "SELECT cap FROM budget WHERE id=1").fetchone()[0] > TRIAL_CAP:
                    raise Denied("real_trial_budget_exceeded")
                fn = execute if a.command == "run" else reconcile
                result = fn(ledger, driver, a.digest)
            else:
                with closing(FakeDriver(ledger.directory / "fake-provider.sqlite", a.fixture)) as driver:
                    fn = execute if a.command == "run" else reconcile
                    result = fn(ledger, driver, a.digest)
    except (Denied, ValueError, OSError, sqlite3.Error) as e:
        result = {"error": str(e) if isinstance(e, (Denied, DriverFailure)) else "invalid_input_or_local_store", "exit_code": 2}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return result.get("exit_code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
