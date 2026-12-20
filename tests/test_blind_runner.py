"""Synthetic data only."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from evaluations import blind_runner as r

PROMPT = dict(question="Một?", facts=["Một."])
LABEL = dict(decision="yes", value=1, refs=[1], executed=False)


@pytest.mark.skipif(sys.platform != "darwin", reason="Seatbelt")
def test_real_sandbox(tmp_path):
    model = tmp_path / "model"
    model.write_bytes(b"allowed")
    binary = Path("/bin/cat")
    cmd = ["/usr/bin/sandbox-exec", "-p", r.profile(binary, model), str(binary)]

    def read(path):
        with r.p.worker_input("private\n\n") as channel:
            return subprocess.run([*cmd, str(path)], stdin=channel, env=r.p.ENV,
                                  capture_output=True, timeout=3)

    assert read(model).stdout == b"allowed"
    assert read("-").stdout == b"private\n\n"
    for name in ("questions", "labels", "log", "outside"):
        path = tmp_path / name
        path.write_bytes(b"blocked")
        result = read(path)
        assert result.returncode == 1 and not result.stdout
        assert b"Operation not permitted" in result.stderr


@pytest.mark.parametrize("tokens", ["[]", "[true]", "[1,1]", json.dumps([0]*1793)])
def test_phases(monkeypatch, tokens):
    calls = []

    def run(model, tool, text, flags, base, stats, context, **opts):
        assert text == r.blind.frame(PROMPT) and context == 2048
        assert opts["private_profile"] and opts["enforce"] is guard
        calls.append(tool)
        if len(calls) == 1:
            assert flags == ["--ids"]
            return tokens
        assert flags == r.FLAGS
        return " broken [end of text]\n"

    guard = object()
    monkeypatch.setattr(r, "profile", lambda *args: "restricted")
    monkeypatch.setattr(r.p, "run", run)
    if tokens == "[1,1]":
        assert r.infer(PROMPT, {}, guard, None) == "broken"
        assert calls == ["llama-tokenize", "llama-completion"]
    else:
        with pytest.raises(ValueError):
            r.infer(PROMPT, {}, guard, None)
        assert calls == ["llama-tokenize"]


def test_seal(tmp_path):
    dest = tmp_path / "attempt"
    outputs = iter([json.dumps(LABEL), '{"value":1,}', ""])

    def labels():
        assert (dest / "seal").read_bytes() == (dest / "scoring").read_bytes()
        return dict.fromkeys("abc", LABEL)

    result = r.batch(dest, dict.fromkeys("abc", PROMPT), lambda _: next(outputs), labels)
    assert result["coverage"] == 2 and result["passed"] == 1 and result["total"] == 3
    with pytest.raises(FileExistsError):
        r.batch(dest, {}, None, None)


def test_stop(tmp_path):
    dest = tmp_path / "attempt"
    seen = []

    def predict(value):
        seen.append(value)
        if value == 2:
            raise RuntimeError
        return "first"

    with pytest.raises(RuntimeError):
        r.batch(dest, dict(a=1, b=2, c=3), predict, None)
    assert seen == [1, 2] and not (dest / "seal").exists()
    assert (dest / "1").read_text() == "first"
    assert r.batch(tmp_path / "empty", {"a": 1}, lambda _: "", None)["score"] is None


def test_private_spawn(monkeypatch):
    from unittest.mock import Mock
    from io import BytesIO

    prompt = r.blind.frame(PROMPT)
    proc = Mock(pid=123, returncode=0, stdout=BytesIO(b"ok"), stderr=BytesIO(b""))
    proc.poll.side_effect = [None, 0, 0]
    proc.stdout.fileno = proc.stderr.fileno = lambda: 1

    def spawn(cmd, **kwargs):
        assert "--stdin" in cmd and prompt not in repr((cmd, kwargs))
        assert kwargs["stdin"].read() == prompt.encode()
        assert kwargs["env"] == r.p.ENV
        return proc

    sample = dict(load=2, pressure=1, available=5000, swap=0)
    monkeypatch.setattr(r.p.subprocess, "Popen", spawn)
    monkeypatch.setattr(r.p.os, "set_blocking", Mock())
    monkeypatch.setattr(r.p, "task_info", lambda pid: r.p.TaskInfo(resident=1024))
    monkeypatch.setattr(r.p, "sample", sample.copy)
    assert r.p.run("dummy", "dummy", prompt, [], sample.copy(), {},
                   private_profile="restricted", enforce=r.RunGuard(0)) == "ok"
    assert proc.stdout.closed and proc.stderr.closed
    proc.wait.assert_called_once()


def test_private_pipe_overflow():
    with pytest.raises(RuntimeError):
        with r.p.worker_input("x" * 2_000_000):
            pytest.fail("partial private payload")
