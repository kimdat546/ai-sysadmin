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
        t.transfer(base, -1)
    assert calls == [(123, t.signal.SIGKILL), (123, 0)]


@pytest.mark.parametrize("data,phase", [(b"abc", "prefix"), (b"abcdef", "full")])
def test_audit_recovery_failure(target, data, phase, monkeypatch, capsys, clock):
    target.write_bytes(data)
    monkeypatch.setattr(t, "lock_host", lambda: None)
    monkeypatch.setattr(os, "sched_setaffinity", lambda *args: None, raising=False)
    monkeypatch.setattr(os, "nice", lambda n: None)
    monkeypatch.setattr(t.resource, "setrlimit", lambda *args: None)
    monkeypatch.setattr(t.e, "sample", dict)

    def idle(base, duration):
        if duration == 10:
            raise RuntimeError("host")
        assert duration == 300

    def transfer(base, fd, *, audit):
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
