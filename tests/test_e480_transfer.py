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
