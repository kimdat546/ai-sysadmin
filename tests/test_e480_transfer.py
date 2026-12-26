import hashlib
import io
import os
import subprocess
import sys

import pytest

from evaluations import e480_transfer as t


@pytest.mark.parametrize("code", [1, 23, 255])
def test_ssh_failure(code):
    with pytest.raises(subprocess.CalledProcessError) as err:
        t.send([sys.executable, "-c", f"print('READY'); exit({code})"], io.BytesIO(b"x"))
    assert err.value.returncode == code


def test_false_success():
    with pytest.raises(RuntimeError):
        t.send([sys.executable, "-c", "pass"], io.BytesIO())


@pytest.mark.parametrize("before,data,mode,error,after", [
    (b"abc", b"def", 0o600, None, b"abcdef"),
    (b"abc", b"d", 0o600, EOFError, b"abcd"),
    (b"abc", b"deg", 0o600, ValueError, b"abcdeg"),
    (b"ab", b"def", 0o600, ValueError, b"ab"),
    (b"abd", b"def", 0o600, ValueError, b"abd"),
    (b"abc", b"def", 0o644, ValueError, b"abc"),
])
def test_resume(tmp_path, monkeypatch, before, data, mode, error, after):
    path = tmp_path/"part"
    path.write_bytes(before)
    path.chmod(mode)
    monkeypatch.setattr(t, "TARGET", path)
    monkeypatch.setattr(t, "OFFSET", 3)
    monkeypatch.setattr(t, "SIZE", 6)
    monkeypatch.setattr(t, "PREFIX", hashlib.sha256(b"abc").hexdigest())
    monkeypatch.setattr(t.e, "LARGE", hashlib.sha256(b"abcdef").hexdigest())
    r, w = os.pipe()
    os.write(w, data)
    os.close(w)
    with path.open("a+b") as dest, os.fdopen(r) as stream:
        if error:
            with pytest.raises(error):
                t.append(dest.fileno(), stream.fileno())
        else:
            t.append(dest.fileno(), stream.fileno())
    assert path.read_bytes() == after


def test_dns_timeout(monkeypatch, capsys):
    def probe(args, timeout):
        if args[0] == "curl":
            assert timeout == .08
            return b"200"
        assert timeout == .06
        raise subprocess.TimeoutExpired(args, timeout)
    monkeypatch.setattr(subprocess, "check_output", probe)
    with pytest.raises(subprocess.TimeoutExpired):
        t.e.health()
    assert "dig" in capsys.readouterr().err


def test_stop_before_health(monkeypatch, capsys):
    base = dict(ram=4100, swap=0, paging=0, pressure=1)
    monkeypatch.setattr(t.e, "sample", lambda: base | dict(pressure=2))
    monkeypatch.setattr(t.e, "health", lambda: pytest.fail("continued after guard"))
    with pytest.raises(RuntimeError, match="memory"):
        t.idle(base, 300)
    assert "'pressure': 2" in capsys.readouterr().err


def test_broken_pipe_status(monkeypatch):
    monkeypatch.setattr(t, "OFFSET", 0)
    script = "import sys; print('READY', flush=True); sys.exit(42)"
    with pytest.raises(subprocess.CalledProcessError) as err:
        t.send([sys.executable, "-c", script], io.BytesIO(bytes(2**21)))
    assert err.value.returncode == 42


def test_only_suffix(monkeypatch):
    monkeypatch.setattr(t, "OFFSET", 3)
    script = """import sys
print('READY', flush=True)
assert sys.stdin.buffer.read() == b'def'
print('VERIFIED')
"""
    t.send([sys.executable, "-c", script], io.BytesIO(b"abcdef"))


@pytest.fixture
def clock(monkeypatch):
    times = [0.0]

    def advance(seconds):
        times.append(times[-1] + seconds)

    monkeypatch.setattr(t, "monotonic", lambda: times[-1])
    monkeypatch.setattr(t, "sleep", advance)
    return times


def test_budget():
    rest = (t.SIZE + t.OFFSET) / t.READ_RATE
    rest += (t.SIZE - t.OFFSET) * t.WRITE_DELAY / t.WRITE_BLOCK
    rest += ((t.SIZE - t.OFFSET + t.WRITE_BATCH - 1) // t.WRITE_BATCH) * t.BATCH_REST
    assert t.TIMEOUT == 3600
    assert rest < t.TIMEOUT - 600


def test_pacing(clock, monkeypatch):
    data = b"abcdefgh"
    calls = []
    monkeypatch.setattr(t, "READ_BLOCK", 3)
    monkeypatch.setattr(t, "READ_RATE", 4)

    def read(fd, n, pos):
        calls.append((clock[-1], n, pos))
        if not pos:
            t.sleep(10)  # stall and short read
            return data[:2]
        return data[pos:pos+n]

    monkeypatch.setattr(os, "pread", read)
    assert t.sha(1, 8, phase="full") == hashlib.sha256(data).hexdigest()
    assert calls == [(0, 3, 0), (10.5, 3, 2), (11.25, 3, 5)]
    assert clock[-1] == 12


@pytest.fixture
def target(tmp_path, monkeypatch, clock):
    path = tmp_path / "part"
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
        f.write(b"abc")
    monkeypatch.setattr(t, "TARGET", path)
    monkeypatch.setattr(t, "OFFSET", 3)
    monkeypatch.setattr(t, "SIZE", 6)
    monkeypatch.setattr(t, "PREFIX", hashlib.sha256(b"abc").hexdigest())
    monkeypatch.setattr(t.e, "LARGE", hashlib.sha256(b"abcdef").hexdigest())
    monkeypatch.setattr(t, "READ_BLOCK", 2)
    return path


@pytest.mark.parametrize("error", [EOFError, OSError])
def test_read_failure(target, monkeypatch, capsys, error):
    def read(fd, n, pos):
        if not pos:
            return b"ab"
        if error is EOFError:
            return b""
        raise OSError

    monkeypatch.setattr(os, "pread", read)
    with target.open("a+b") as f, pytest.raises(error):
        t.append(f.fileno(), -1)
    out, err = capsys.readouterr()
    assert not out and "prefix incomplete 2" in err
    assert target.read_bytes() == b"abc"


def test_thermal_stop(monkeypatch, clock):
    base = dict(ram=4100, swap=0, paging=0, pressure=1, psi=[0]*3, disk=10, load=0)
    calls = []
    monkeypatch.setattr(t.e, "sample", lambda: base | dict(temp=65))
    monkeypatch.setattr(os, "fork", lambda: 123)
    monkeypatch.setattr(os, "dup2", lambda *args: None)
    monkeypatch.setattr(os, "kill", lambda *args: calls.append(args))
    monkeypatch.setattr(os, "waitpid", lambda *args: calls.append(args))
    with pytest.raises(RuntimeError, match="host"):
        t.transfer(base, -1, check=lambda *args: None)
    assert calls == [(123, t.signal.SIGKILL), (123, 0)]


@pytest.fixture
def fake_host(monkeypatch):
    monkeypatch.setattr(t, "session_guard", lambda: lambda: None)
    monkeypatch.setattr(t, "check_workers", lambda: None)
    monkeypatch.setattr(t, "lock_host", lambda: None)
    monkeypatch.setattr(os, "sched_setaffinity", lambda *args: None, raising=False)
    monkeypatch.setattr(os, "nice", lambda n: None)
    monkeypatch.setattr(t.resource, "setrlimit", lambda *args: None)
    monkeypatch.setattr(t.e, "sample", dict)


def test_audit_recovery_failure(fake_host, target, monkeypatch, capsys, clock):
    data, phase = b"abc", "prefix"
    target.write_bytes(data)
    def idle(base, duration, *, check):
        if duration == 10:
            raise RuntimeError("host")
        assert duration == 300

    def transfer(base, fd, *, check, audit):
        assert audit
        assert t.fcntl.fcntl(fd, t.fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
        t.verify_target(fd, os.fstat(fd).st_size)

    monkeypatch.setattr(t, "idle", idle)
    monkeypatch.setattr(t, "transfer", transfer)
    with pytest.raises(RuntimeError, match="host"):
        t.remote("audit")
    out, err = capsys.readouterr()
    assert not out and f"{phase} sha256 match {len(data)}" in err
    assert "recovery failed" in err
    assert clock[-2] == len(data) / t.READ_RATE
    assert target.read_bytes() == data


def test_output_before_failure(capsys):
    script = "import sys; print('READY'); print('VERIFIED'); sys.exit(17)"
    with pytest.raises(subprocess.CalledProcessError) as exc:
        t.send([sys.executable, "-c", script], io.BytesIO())
    assert exc.value.returncode == 17 and exc.value.output == b"VERIFIED\n"
    assert "verified marker True ssh exit 17" in capsys.readouterr().err


def test_no_send_without_ready():
    script = """import sys
print('NOT READY', flush=True)
assert sys.stdin.buffer.read() == b''
print('VERIFIED')
"""
    src = io.BytesIO(b"secret")
    with pytest.raises(RuntimeError, match="no verification"):
        t.send([sys.executable, "-c", script], src)
    assert src.tell() == 0


def test_append_then_read_error(target, monkeypatch, capsys, clock):
    pread = os.pread

    def read(fd, n, pos):
        if pos == 4:
            raise OSError
        return pread(fd, n, pos)

    monkeypatch.setattr(os, "pread", read)
    r, w = os.pipe()
    os.write(w, b"def")
    os.close(w)
    with target.open("a+b") as f, os.fdopen(r, "rb") as stream, pytest.raises(OSError):
        t.append(f.fileno(), stream.fileno())
    out, err = capsys.readouterr()
    assert out == "READY\n"
    assert "prefix sha256 match 3" in err and "append synced 3" in err
    assert "full incomplete 4" in err and "full sha256 match" not in err
    assert target.read_bytes() == b"abcdef"


def test_audit_rejects_partial_suffix(target, capsys):
    target.write_bytes(b"abcd")
    with target.open("rb") as f, pytest.raises(ValueError, match="unexpected size"):
        t.verify_target(f.fileno(), 4)
    assert not capsys.readouterr().out


def test_checkpoint_schedule(clock, monkeypatch, capsys):
    from types import SimpleNamespace

    assert t.OFFSET == 839090176 == 397410304 + 441679872
    assert t.SIZE - t.OFFSET == 443349408
    assert t.PREFIX == "4ef0e6017b25b1792b44bdbbf5b03a602576ba90a4710a067df11adce8ec9baa"
    pos = t.OFFSET
    events = []
    pauses = []

    def digest(fd, length, *, phase):
        events.append((phase, length))
        assert length == pos
        assert capsys.readouterr().out == ("" if phase == "prefix" else "READY\n")
        t.sleep(length / t.READ_RATE)
        return t.PREFIX if phase == "prefix" else t.e.LARGE

    def write(fd, data):
        nonlocal pos
        assert 0 < len(data) <= min(32768, (1 << 20) - (pos-t.OFFSET) % (1 << 20))
        pos += len(data)
        return len(data)

    def sleep(seconds):
        if 1 <= seconds < 100:
            assert seconds == 2
            pauses.append(pos)
        clock.append(clock[-1] + seconds)

    monkeypatch.setattr(t, "sleep", sleep)
    monkeypatch.setattr(t, "sha", digest)
    monkeypatch.setattr(t, "check_file", lambda fd, path, n: events.append(("stat", n)))
    monkeypatch.setattr(t, "os", SimpleNamespace(
        read=lambda fd, n: bytes(min(n, 23001, t.SIZE-pos)), write=write,
        fsync=lambda fd: events.append(("sync", pos))))
    t.append(1, 0)
    assert events[:3] == [("stat", t.OFFSET), ("prefix", t.OFFSET), ("stat", t.OFFSET)]
    assert events[-4:] == [("sync", t.SIZE), ("stat", t.SIZE), ("full", t.SIZE), ("stat", t.SIZE)]
    assert pauses == list(range(t.OFFSET + 2**20, t.SIZE, 2**20)) + [t.SIZE]
    assert clock[-1] == pytest.approx(2738.111665)


@pytest.mark.parametrize("failure", ["extra", "short", "sync", "changed"])
def test_append_stops(target, monkeypatch, capsys, failure):
    r, w = os.pipe()
    os.write(w, b"def!" if failure == "extra" else b"def")
    os.close(w)
    if failure == "short":
        monkeypatch.setattr(os, "write", lambda fd, data: 1)
    if failure == "changed":
        target.write_bytes(b"abX")

    def sync(fd):
        assert failure == "sync"
        raise OSError("fsync")

    monkeypatch.setattr(os, "fsync", sync)
    with target.open("a+b") as f, os.fdopen(r, "rb") as stream, pytest.raises((OSError, ValueError)):
        t.append(f.fileno(), stream.fileno())
    out, err = capsys.readouterr()
    assert out == ("" if failure == "changed" else "READY\n")
    assert "full start" not in err and "append synced" not in err


@pytest.mark.parametrize("fault", ["heat", "probe", "timeout", "lag", "setup", "group"])
def test_supervisor_while_worker_paused(clock, monkeypatch, fault):
    base = dict(ram=4100, swap=0, paging=0, pressure=1, psi=[0]*3, disk=10, load=0, temp=40)
    calls = []

    def probe():
        calls.append("health")
        if fault == "probe":
            raise OSError("probe")
        if fault == "lag":
            t.sleep(.2)

    dup2 = os.dup2

    def redirect(src, dest):
        if dest != 0:
            return dup2(src, dest)
        if fault == "setup":
            raise OSError("setup")

    monkeypatch.setattr(t, "TIMEOUT", 3)
    monkeypatch.setattr(t.e, "health", probe)
    monkeypatch.setattr(t.e, "sample", lambda: base | dict(temp=67 if fault == "heat" and clock[-1] > 2 else 40))
    monkeypatch.setattr(os, "fork", lambda: 123)
    monkeypatch.setattr(os, "dup2", redirect)
    monkeypatch.setattr(os, "kill", lambda *args: calls.append(args))
    monkeypatch.setattr(os, "waitpid", lambda pid, flags: (0, 0) if flags else calls.append((pid, flags)))
    def check(pid=None):
        if fault == "group" and pid == 123:
            raise RuntimeError("worker left session")

    error = dict(group=RuntimeError, timeout=TimeoutError, heat=RuntimeError, lag=RuntimeError).get(fault, OSError)
    with pytest.raises(error):
        t.transfer(base, -1, check=check)
    assert calls == ([] if fault in ("setup", "group") else ["health"]) + [(123, t.signal.SIGKILL), (123, 0)]
    assert clock[-1] < (3.05 if fault == "timeout" else 2.3)


@pytest.mark.parametrize("mode", ["audit", "resume"])
def test_busy_target(fake_host, target, monkeypatch, mode, capsys):
    monkeypatch.setattr(t, "idle", lambda *args, **kwargs: None)
    monkeypatch.setattr(t, "transfer", lambda *args, **kwargs: pytest.fail("busy"))
    with target.open("rb") as locked:
        t.fcntl.flock(locked, t.fcntl.LOCK_EX | t.fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            t.remote(mode)
    assert not capsys.readouterr().out
    assert target.read_bytes() == b"abc"


def test_source_changed_at_ready(target):
    target.write_bytes(b"abcdef")
    script = "import sys; print('READY', flush=True); assert not sys.stdin.buffer.read()"
    with target.open("rb") as src:
        t.verify_source(src.fileno(), target)
        target.write_bytes(b"abcdeX")
        with pytest.raises(ValueError, match="source digest"):
            t.send([sys.executable, "-c", script], src, path=target)
        assert src.tell() == 0


@pytest.fixture
def session(tmp_path, monkeypatch):
    group = tmp_path/"session.scope"
    group.mkdir()
    (tmp_path/"self").mkdir()
    (tmp_path/"self/cgroup").write_text("0::/session.scope\n")
    parent = tmp_path/str(os.getppid())
    parent.mkdir()
    (parent/"comm").write_text("sshd-session\n")
    for name, value in {
        "cgroup.procs": f"{os.getpid()}\n{os.getppid()}\n",
        "cpu.max": "100000 100000", "cpuset.cpus.effective": "0",
        "memory.max": str(2**31), "memory.swap.max": "0",
    }.items():
        (group/name).write_text(value)
    monkeypatch.setattr(os, "sched_getaffinity", lambda pid: {0}, raising=False)
    return group


@pytest.mark.parametrize("key,value", [
    ("cpu.max", "max 100000"), ("cpu.max", "100001 100000"),
    ("cpuset.cpus.effective", "0-7"), ("memory.max", "max"),
    ("memory.max", str(2**31+1)), ("memory.swap.max", "1"),
    ("cgroup.procs", str(os.getpid())), ("memory.max", None),
])
def test_session_drift(session, key, value):
    check = t.session_guard(session.parent, session.parent)
    if value is None:
        (session/key).rename(session/"missing")
    else:
        (session/key).write_text(value)
    with pytest.raises((RuntimeError, ValueError, OSError)):
        check()


def test_fork_outside_session(session, monkeypatch):
    check = t.session_guard(session.parent, session.parent)
    monkeypatch.setattr(os, "getpid", lambda: 999999)
    with pytest.raises(RuntimeError):
        check()


@pytest.mark.parametrize("mode", ["audit", "resume"])
def test_unbounded_before_lock(session, monkeypatch, mode):
    (session/"cpu.max").write_text("max 100000")
    guard = t.session_guard
    monkeypatch.setattr(t, "session_guard", lambda: guard(session.parent, session.parent))
    monkeypatch.setattr(t, "lock_host", lambda: pytest.fail("continued"))
    with pytest.raises(RuntimeError, match="unbounded"):
        t.remote(mode)


def test_audit_rejects_full_before_fork(fake_host, target, monkeypatch):
    target.write_bytes(b"abcdef")
    monkeypatch.setattr(t, "idle", lambda *args, **kwargs: None)
    monkeypatch.setattr(t, "transfer", lambda *args, **kwargs: pytest.fail("fork"))
    with pytest.raises(ValueError, match="unsafe file"):
        t.remote("audit")


def test_audit_source_lock(target, monkeypatch):
    monkeypatch.chdir(target.parent)
    source = target.parent/".local/pilot/model.gguf"
    source.parent.mkdir(parents=True)
    target.rename(source)
    source.write_bytes(b"abcdef")

    def run(cmd, *, stdin, stdout, check):
        assert stdin == subprocess.DEVNULL and check
        with source.open("rb") as other, pytest.raises(BlockingIOError):
            t.fcntl.flock(other, t.fcntl.LOCK_EX | t.fcntl.LOCK_NB)
        source.write_bytes(b"abcdeX")
        return subprocess.CompletedProcess(cmd, 0, b"AUDITED\n")

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(ValueError, match="source digest"):
        t.main("audit")


def test_worker_membership(session):
    check = t.session_guard(session.parent, session.parent)
    worker = session.parent/"999999"
    worker.mkdir()
    (worker/"stat").write_text("999999 (job) S 1")
    with pytest.raises(RuntimeError, match="worker left"):
        check(999999)
    (worker/"stat").write_text("999999 (job) Z 1")
    check(999999)


def test_no_limit_increase(monkeypatch):
    applied = []
    monkeypatch.setattr(t.resource, "getrlimit", lambda kind: (10, t.resource.RLIM_INFINITY))
    monkeypatch.setattr(t.resource, "setrlimit", lambda kind, pair: applied.append(pair))
    t.lower_limit(t.resource.RLIMIT_AS, 20)
    assert applied == [(10, 20)]
