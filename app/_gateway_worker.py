"""One fixed synthetic response per Python child. No tasks, DB handles or clients."""
from contextlib import contextmanager
from enum import Enum
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
from threading import local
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
_dispatch = local()


@contextmanager
def inherit_guard(fd):
    """Scope the sidecar to synchronous dispatch, including wrapped fixtures."""
    previous = getattr(_dispatch, "guard", None)
    _dispatch.guard = fd
    try:
        yield
    finally:
        _dispatch.guard = previous


def _respond(case):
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


# No guard crosses the first exec. EOF before authorization must stop dispatch.
# ITIMER_REAL survives the second exec, including site and audit-hook startup.
_BOOTSTRAP = """
import signal
signal.signal(signal.SIGALRM, signal.SIG_DFL)
signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGALRM})
signal.alarm(6)
import os, socket, sys
with socket.socket(fileno=0) as channel:
    channel.sendall(b"R")
    data, fds, flags, _ = socket.recv_fds(channel, 1, 1)
    if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
        raise SystemExit(1)
    if data == b"G" and len(fds) == 1 and fds[0] > 2:
        os.set_inheritable(fds[0], True)
    elif data != b"N" or fds:
        raise SystemExit(1)
null = os.open(os.devnull, os.O_RDONLY)
if null != 0:
    raise SystemExit(1)
os.set_inheritable(0, True)
os.execv(sys.executable, [sys.executable, "-I", "-B", *sys.argv[1:]])
"""


def _worker_args(case):
    return [str(Path(__file__).resolve()), case.value]


def _remaining(deadline):
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise TimeoutError("worker startup timed out")
    return seconds


def _spawn(case, deadline):
    # An exec boundary, even if called from a thread with an open SQLite connection.
    if type(case) is not FixtureCase:
        raise ValueError("expected a fixed fixture case")
    guard = getattr(_dispatch, "guard", None)
    if guard is not None and guard < 3:
        raise OSError("worker stdio would replace the ledger guard")
    channel, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    with channel, peer:
        child = subprocess.Popen(
            [sys.executable, "-I", "-B", "-S", "-c", _BOOTSTRAP, *_worker_args(case)],
            cwd="/", env={}, close_fds=True, stdin=peer,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
        )
        try:
            peer.close()
            channel.settimeout(_remaining(deadline))
            if channel.recv(1) != b"R":
                raise OSError("worker bootstrap failed")
            channel.settimeout(_remaining(deadline))
            if guard is None:
                channel.sendall(b"N")
            elif socket.send_fds(channel, [b"G"], [guard]) != 1:
                raise OSError("worker guard transfer failed")
            channel.close()
            return child
        except BaseException:
            with child:
                child.kill()
            raise


def run(case: FixtureCase) -> str:
    """Require timely exit AND one exact receipt on the per-attempt pipe."""
    deadline = monotonic() + TIMEOUT_SECONDS
    try:
        child = _spawn(case, deadline)
    except TimeoutError:
        return "unknown"
    with child:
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
