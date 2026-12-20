"""One fixed synthetic response per Python child. No tasks, DB handles or clients."""
from enum import Enum
import os
from pathlib import Path
import signal
import subprocess
import sys
from time import monotonic, sleep


class FixtureCase(Enum):
    USED = "used"
    UNUSED = "unused"
    UNKNOWN = "unknown"
    HANG = "hang"
    CRASH = "crash"
    MALFORMED = "malformed"
    LATE = "late"


TIMEOUT_SECONDS = 1.0


def _respond(case):
    # Backstop for the synthetic hang if the supervising process itself dies.
    signal.alarm(6)
    if case is FixtureCase.HANG:
        os.write(1, b"unused\n")
        signal.pause()
    elif case is FixtureCase.CRASH:
        os.write(1, b"unused\n")
        os._exit(73)
    elif case is FixtureCase.MALFORMED:
        os.write(1, b"unused\nused\n")
    elif case is FixtureCase.LATE:
        sleep(3)
        os.write(1, b"unused\n")
    else:
        os.write(1, (case.value + "\n").encode("ascii"))


def _spawn(case):
    # An exec boundary, even if called from a thread with an open SQLite connection.
    if type(case) is not FixtureCase:
        raise ValueError("expected a fixed fixture case")
    return subprocess.Popen(
        [sys.executable, "-I", "-B", str(Path(__file__).resolve()), case.value],
        cwd="/", env={}, close_fds=True, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
    )


def run(case: FixtureCase) -> str:
    """Require timely exit AND one exact receipt on the per-attempt pipe."""
    deadline = monotonic() + TIMEOUT_SECONDS
    with _spawn(case) as child:
        try:
            status = child.wait(timeout=max(0, deadline - monotonic()))
            if status != 0 or monotonic() >= deadline:
                return "unknown"
            # Never buffer arbitrary output. An overfull pipe times out in wait.
            os.set_blocking(child.stdout.fileno(), False)
            reply = child.stdout.read(8)
            if child.stdout.read(1) != b"" or monotonic() >= deadline:
                return "unknown"
            return {b"used\n": "used", b"unused\n": "unused"}.get(reply, "unknown")
        except subprocess.TimeoutExpired:
            return "unknown"
        finally:
            # Also runs on parent interruption. Reap before releasing the ledger guard.
            if child.returncode is None:
                child.kill()
                child.wait()


if __name__ == "__main__":
    _respond(FixtureCase(sys.argv[1]))
