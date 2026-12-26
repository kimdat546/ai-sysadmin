"""Narrow SYS-019 driver contract. No subprocess, network, cloud or host environment."""
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
import os
import sqlite3
import stat
from typing import Literal, Protocol

REPO = "kimdat546/ai-sysadmin"
BRANCHES = ("main", "feat/e480-pilot")
COMMAND = ("python", "-m", "pytest", "-W", "error")
SCENARIOS = ("success", "job_failed", "timeout", "interrupt", "create_uncertain",
             "stop_failed", "unknown_state", "too_much_output")


@dataclass(frozen=True)
class Spec:
    repository: str
    commit: str
    argv: tuple[str, ...] = COMMAND
    env: tuple = ()
    branch: str = "feat/e480-pilot"


@dataclass(frozen=True)
class Receipt:
    intent: str
    sandbox_id: str
    state: Literal["running", "stopping", "stopped", "unknown"]


class Driver(Protocol):
    def create(self, intent: str, size: str, ttl_seconds: int, *, on_timeout: str) -> Receipt: ...
    def receipt(self, intent: str) -> Receipt | None:
        """Lookup a creation receipt for exactly this intent, never a name or a list."""
        ...
    def run(self, sandbox_id: str, spec: Spec, output: Callable[[bytes], None]) -> int: ...
    def stop(self, sandbox_id: str) -> None: ...
    def inspect(self, sandbox_id: str) -> Receipt | None: ...


class LockedSbx:
    def reject(self, *args, **kwargs):
        raise PermissionError("sbx_driver_locked")

    create = receipt = run = stop = inspect = reject


class FakeDriver:
    """Isolated fake provider store survives executor death; no commands run.

    Missing receipt is deliberately inconclusive. Scenario selection changes fake
    replies, never the approved workload. Never use this store for a real driver.
    """
    def __init__(self, path: Path, scenario: str = "success"):
        if scenario not in SCENARIOS:
            raise ValueError("invalid_fixture")
        self.scenario = scenario
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            st = os.fstat(fd)
            if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or
                    st.st_uid != os.getuid() or st.st_mode & 0o077):
                raise ValueError("private_fixture_store_required")
        finally:
            os.close(fd)
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute("""CREATE TABLE IF NOT EXISTS fake_resources(
            intent TEXT PRIMARY KEY, sid TEXT UNIQUE NOT NULL, state TEXT NOT NULL)""")

    def create(self, intent, size, ttl_seconds, *, on_timeout):
        assert on_timeout == "stop" and 1 <= ttl_seconds <= 3600
        sid = "sbx_fixture_" + intent
        self.db.execute("INSERT INTO fake_resources VALUES(?,?,'running')", (intent, sid))
        if self.scenario == "create_uncertain":
            raise OSError("fixture dropped the create reply")
        return self.receipt(intent)

    def receipt(self, intent):
        r = self.db.execute("SELECT * FROM fake_resources WHERE intent=?", (intent,)).fetchone()
        return Receipt(*r) if r else None

    def run(self, sandbox_id, spec, output):
        assert spec.repository == REPO and spec.argv == COMMAND and not spec.env
        assert self.db.execute("SELECT state FROM fake_resources WHERE sid=?", (sandbox_id,)).fetchone() == ("running",)
        if self.scenario == "timeout":
            raise TimeoutError
        if self.scenario == "interrupt":
            raise KeyboardInterrupt
        if self.scenario == "too_much_output":
            for _ in range(1025):
                output(b"x" * 1024)
        output(b"synthetic pytest result\n")
        return int(self.scenario == "job_failed")

    def stop(self, sandbox_id):
        if self.scenario == "stop_failed":
            raise OSError("fixture stop failed")
        self.db.execute("UPDATE fake_resources SET state='stopped' WHERE sid=?", (sandbox_id,))

    def inspect(self, sandbox_id):
        r = self.db.execute("SELECT * FROM fake_resources WHERE sid=?", (sandbox_id,)).fetchone()
        if not r:
            return None
        return Receipt(*r[:2], "unknown" if self.scenario == "unknown_state" else r[2])

    def close(self):
        self.db.close()
