"""SYS-019's owner-private, file-backed budget ledger; unrelated to advice databases."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import stat
import time
from uuid import uuid4
from hashlib import sha256

from app import placement_priority as placement
from app.sandbox_driver import REPO, BRANCHES
from app.sandbox_sbx import SBX_VERSION, IMAGE_REF, PLATFORM, NETWORK

JOB = "repo-pytest"
MAX_MICROS = 10**12


class Denied(ValueError):
    pass


def positive(n, maximum):
    return type(n) is int and 1 <= n <= maximum


def exact_hex(s, length):
    return isinstance(s, str) and len(s) == length and all(c in "0123456789abcdef" for c in s)


def canon(plan):
    return json.dumps(plan, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def fingerprint(plan):
    return sha256(canon(plan).encode()).hexdigest()


def make_plan(job, commit, ram_mb, minutes, cap, expires_at, *, nonce=None, mode="fixture", branch=None):
    if job != JOB or not exact_hex(commit, 40):
        raise Denied("job_or_commit_invalid")
    if not (positive(minutes, 60) and positive(ram_mb, 10**9) and
            positive(cap, MAX_MICROS) and positive(expires_at, 2**53)):
        raise Denied("plan_limits_invalid")
    work = placement.Work(ram_mb=ram_mb, minutes=minutes)
    size = placement.docker_size(placement.required_bytes(work))
    if not size:
        raise Denied("size_unavailable")
    name, vcpus, _ = size
    cost = placement.docker_credit_microusd(vcpus, minutes * 60)
    if cost > cap:
        raise Denied("plan_credit_cap_exceeded")
    if mode not in ("fixture", "real"):
        raise Denied("invalid_ledger_mode")
    plan = dict(version=1, driver="fixture-only", job=job, repository=REPO, commit=commit,
                ram_mb=ram_mb, size=name, vcpus=vcpus, max_minutes=minutes,
                estimate_microusd=cost, cap_microusd=cap, expires_at=expires_at,
                nonce=uuid4().hex if nonce is None else nonce)
    if mode == "real":
        if branch not in BRANCHES:
            raise Denied("approved_branch_required")
        plan.update(version=3, driver="sbx-real", branch=branch, sbx_version=SBX_VERSION,
                    image_ref=IMAGE_REF, platform=PLATFORM, network=list(NETWORK),
                    network_policy="account-allow-all", on_timeout="stop")
    return plan


class Ledger:
    def __init__(self, directory: Path, *, total=None, mode="fixture"):
        if mode not in ("fixture", "real"):
            raise Denied("invalid_ledger_mode")
        self.mode = mode
        directory = Path(directory)
        if total is not None:
            if not positive(total, MAX_MICROS):
                raise Denied("invalid_total_budget")
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = directory.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise Denied("private_directory_required")
        self.directory = directory.resolve()
        self.path = self.directory / ("sandbox-fixture-v1.sqlite" if mode == "fixture" else "sandbox-real-v2.sqlite")
        if total is not None:
            fd = os.open(self.path, os.O_RDWR | os.O_NOFOLLOW | os.O_CREAT, 0o600)
            os.close(fd)
        st = self.path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o077 or st.st_uid != os.getuid():
            raise Denied("private_ledger_required")
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA synchronous=FULL")
        try:
            if total is not None:
                with self.atomic():
                    self.db.execute("CREATE TABLE IF NOT EXISTS budget(id INTEGER PRIMARY KEY CHECK(id=1), cap INTEGER NOT NULL)")
                    self.db.execute("INSERT OR IGNORE INTO budget VALUES(1,?)", (total,))
                    if self.db.execute("SELECT cap FROM budget WHERE id=1").fetchone()[0] != total:
                        raise Denied("ledger_cap_fixed")
                    self.db.execute("""CREATE TABLE IF NOT EXISTS plans(
                        hash TEXT PRIMARY KEY, data TEXT NOT NULL, approval TEXT NOT NULL)""")
                    self.db.execute("""CREATE TABLE IF NOT EXISTS runs(hash TEXT PRIMARY KEY,
                        intent TEXT NOT NULL UNIQUE, sid TEXT UNIQUE, state TEXT NOT NULL,
                        outcome TEXT NOT NULL, started_ns INTEGER NOT NULL, hold INTEGER NOT NULL,
                        seconds INTEGER, actual INTEGER)""")
                    if mode == "real":
                        self.db.execute("""CREATE TABLE IF NOT EXISTS evidence(
                            hash TEXT PRIMARY KEY, pytest_output BLOB NOT NULL, schemas TEXT NOT NULL)""")
                        self.db.execute("""CREATE TABLE IF NOT EXISTS owner_attestations(
                            hash TEXT PRIMARY KEY, intent TEXT NOT NULL, sid TEXT, prior TEXT NOT NULL,
                            attested_at INTEGER NOT NULL, seconds INTEGER NOT NULL, cost INTEGER NOT NULL,
                            source TEXT NOT NULL CHECK(source='owner-manual'))""")
        except BaseException:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    @contextmanager
    def atomic(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    @contextmanager
    def ownership_lock(self, *, recovery):
        # Same lock model as gateway._workers: allow concurrent jobs but never
        # let recovery stop an active owner. Kernel releases on process death.
        fd = os.open(self.directory / ("workers.lock" if self.mode == "fixture" else "real-workers.lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            st = os.fstat(fd)
            if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or
                    st.st_mode & 0o077 or st.st_uid != os.getuid()):
                raise Denied("private_lock_required")
            try:
                fcntl.flock(fd, (fcntl.LOCK_EX if recovery else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Denied("executor_or_recovery_active") from None
            yield
        finally:
            os.close(fd)

    def save(self, plan):
        if plan.get("driver") != ("fixture-only" if self.mode == "fixture" else "sbx-real"):
            raise Denied("ledger_plan_mode_mismatch")
        h = fingerprint(plan)
        self.db.execute("INSERT INTO plans VALUES(?,?,'proposed')", (h, canon(plan)))
        return h

    def read(self, h):
        if not exact_hex(h, 64):
            raise Denied("invalid_plan_digest")
        row = self.db.execute("SELECT data FROM plans WHERE hash=?", (h,)).fetchone()
        if row is None:
            raise Denied("plan_not_found")
        try:
            p = json.loads(row[0])
        except (TypeError, ValueError, RecursionError):
            raise Denied("plan_fields_mismatch") from None
        if type(p) is not dict or fingerprint(p) != h or not exact_hex(p.get("nonce"), 32):
            raise Denied("plan_digest_mismatch")
        try:
            expected = make_plan(p["job"], p["commit"], p["ram_mb"], p["max_minutes"],
                                 p["cap_microusd"], p["expires_at"], nonce=p["nonce"], mode=self.mode, branch=p.get("branch"))
        except (KeyError, ValueError, TypeError):
            raise Denied("plan_fields_mismatch") from None
        if canon(p) != canon(expected):
            raise Denied("plan_fields_mismatch")
        return p

    def approve(self, h):
        with self.atomic():
            p = self.read(h)
            if p["expires_at"] <= time.time():
                raise Denied("approval_expired")
            if not self.db.execute("UPDATE plans SET approval='approved' WHERE hash=? AND approval='proposed'", (h,)).rowcount:
                raise Denied("approval_not_available")
            return p

    def _reservable(self, h):
        p = self.read(h)
        if p["expires_at"] <= time.time():
            raise Denied("approval_expired")
        approval = self.db.execute("SELECT approval FROM plans WHERE hash=?", (h,)).fetchone()[0]
        if approval != "approved":
            raise Denied("explicit_unused_approval_required")
        if self.mode == "real" and self.db.execute(
                "SELECT 1 FROM runs WHERE state NOT IN ('settled','owner_settled') LIMIT 1").fetchone():
            raise Denied("real_unsettled_run")
        used = self.db.execute("SELECT COALESCE(SUM(hold+COALESCE(actual,0)),0) FROM runs").fetchone()[0]
        if used + p["cap_microusd"] > self.db.execute("SELECT cap FROM budget WHERE id=1").fetchone()[0]:
            raise Denied("total_budget_exceeded")
        return p

    def check_reservable(self, h):
        """Check before a read-only provider preflight; reserve repeats atomically."""
        with self.atomic():
            return self._reservable(h)

    def reserve(self, h):
        with self.atomic():
            p = self._reservable(h)
            self.db.execute("UPDATE plans SET approval='consumed' WHERE hash=?", (h,))
            self.db.execute("""INSERT INTO runs(hash,intent,state,outcome,started_ns,hold)
                              VALUES(?,?,'intent','interrupted',?,?)""",
                            (h, uuid4().hex, time.time_ns(), p["cap_microusd"]))
        return p

    def run(self, h):
        return self.db.execute("SELECT * FROM runs WHERE hash=?", (h,)).fetchone()


    def attest_stopped(self, h, seconds, *, confirm):
        """Owner-only local attestation, not provider evidence; never invokes driver."""
        if self.mode != "real" or confirm is not True or (type(seconds) is not int or not 0 <= seconds <= 31_536_000):
            raise Denied("explicit_real_attestation_required")
        with self.ownership_lock(recovery=True), self.atomic():
            plan = self.read(h)
            row = self.run(h)
            if row is None or row["state"] not in ("unknown", "clock_unknown") or row["hold"] <= 0:
                raise Denied("unknown_run_required")
            if seconds == 0 and row["sid"] is not None:
                raise Denied("zero_seconds_requires_no_id")
            cost = placement.docker_credit_microusd(plan["vcpus"], seconds)
            self.db.execute("INSERT INTO owner_attestations VALUES(?,?,?,?,?,?,?,'owner-manual')",
                            (h, row["intent"], row["sid"], row["state"], int(time.time()), seconds, cost))
            outcome = "cap_overrun" if cost > row["hold"] else "owner_attested_stopped"
            self.db.execute("""UPDATE runs SET state='owner_settled',outcome=?, hold=0,
                               seconds=?,actual=? WHERE hash=?""", (outcome, seconds, cost, h))
        return self.run(h)
