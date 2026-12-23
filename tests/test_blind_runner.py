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


def test_backend_discovery_is_one_completion_directory_literal(monkeypatch, tmp_path):
    prefix = tmp_path / "prefix"
    exe_dir = prefix / "bin"
    exe_dir.mkdir(parents=True)
    tokenizer, completion = (exe_dir / n for n in ("llama-tokenize", "llama-completion"))
    weights = tmp_path / "weights"
    for path in (tokenizer, completion, weights):
        path.touch()
    # Homebrew opt paths are symlinks. Verify the resolved literal, not the alias.
    opt = prefix / "opt"
    opt.mkdir()
    cellar = tmp_path / "cellar ggml"
    cellar.mkdir()
    (opt / "ggml").symlink_to(cellar, target_is_directory=True)
    for name in ("libomp/lib/libomp.dylib", "llama.cpp/lib/libllama.1.dylib",
                 "llama.cpp/lib/libllama-common.1.dylib", "ggml/lib/libggml.1.dylib",
                 "ggml/lib/libggml-base.1.dylib", "openssl@4/lib/libssl.4.dylib",
                 "openssl@4/lib/libcrypto.4.dylib", "ggml/libexec/libggml-cpu-apple_m4.so",
                 "llama.cpp/lib/libllama-completion-impl.dylib"):
        path = opt / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    monkeypatch.setattr(r.p, "BIN", exe_dir)
    monkeypatch.setattr(r.p, "HASHES", {completion: "unused", tokenizer: "unused"})
    literal = json.dumps(str(cellar / "libexec"))
    rule = f"(allow file-read-data (literal {literal}))"
    listing = r.profile(completion, weights)
    assert listing.splitlines().count(rule) == 1 and listing.count(literal) == 1
    assert literal not in r.profile(tokenizer, weights)
    assert listing.count(".so") == 1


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
    dest.mkdir()
    outputs = iter([json.dumps(LABEL), '{"value":1,}', ""])

    digest = r.seal_outputs(dest, dict.fromkeys("abc", PROMPT), lambda _: next(outputs))
    assert digest == (dest / "seal").read_bytes()
    assert r.hashlib.sha256((dest / "batch").read_bytes()).digest() == digest
    assert json.loads((dest / "batch").read_bytes()) == {
        "a": json.dumps(LABEL), "b": '{"value":1,}', "c": ""}
    with pytest.raises(FileExistsError):
        r.seal_outputs(dest, {"a": PROMPT}, lambda _: "second")


def test_stop(tmp_path):
    dest = tmp_path / "attempt"
    dest.mkdir()
    seen = []

    def predict(value):
        seen.append(value)
        if value == 2:
            raise RuntimeError
        return "first"

    with pytest.raises(RuntimeError):
        r.seal_outputs(dest, dict(a=1, b=2, c=3), predict)
    assert seen == [1, 2] and not (dest / "seal").exists()
    assert (dest / "1").read_text() == "first"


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


def test_locked_fixture(tmp_path, monkeypatch):
    import fcntl
    import hashlib

    root = tmp_path / "toy"
    root.mkdir()
    keys = [format(i, "016x") for i in range(12)]
    questions = {k: dict(question=f"Toy {i}?", facts=["Toy."]) for i, k in enumerate(keys)}
    families = {k: "toy-" + chr(97 + i) for i, k in enumerate(keys)}
    lock = {}
    for name, value in zip(r.h.FILES, (questions, families, dict.fromkeys(keys, LABEL))):
        raw = json.dumps(value).encode()
        (root / (name + ".json")).write_bytes(raw)
        lock[name] = hashlib.sha256(raw).hexdigest()
    manifest = json.dumps(lock).encode()
    (root / "lock.json").write_bytes(manifest)
    monkeypatch.setattr(r.h, "ROOT", root)
    monkeypatch.setattr(r.p, "ROOT", tmp_path)
    monkeypatch.setattr(r.sys, "platform", "darwin")
    monkeypatch.setattr(r.sys, "version_info", (3, 12, 13))
    digest = hashlib.sha256(b"").hexdigest()
    monkeypatch.setattr(r.p, "MODELS", {"0.6B": ("toy.gguf", digest)})
    monkeypatch.setattr(r.p, "HASHES", {tmp_path / name: digest for name in ("one", "two")})
    for path in [*r.p.HASHES, tmp_path / "toy.gguf", tmp_path / "pilot.lock"]:
        path.touch()
    clock = []
    monkeypatch.setattr(r.time, "sleep", clock.append)
    monkeypatch.setattr(r.time, "monotonic", lambda: sum(clock))
    samples = []
    seen = []

    def verify_lock():
        with (tmp_path / "pilot.lock").open() as stream, pytest.raises(BlockingIOError):
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def sample():
        verify_lock()
        samples.append(sum(clock))
        return dict(load=2, available=5000, pressure=1, swap=1)

    def predict(prompt, base, guard, model):
        verify_lock()
        assert len(samples) == 22 and guard.floor == 2 and guard.swap == 1
        seen.append(prompt)
        return json.dumps(LABEL)

    monkeypatch.setattr(r.p, "sample", sample)
    monkeypatch.setattr(r, "infer", predict)
    from evaluations import transport_tokens
    monkeypatch.setattr(transport_tokens, "compare", lambda *args: 1)
    result = r.locked_run(2, hashlib.sha256(manifest).digest(),
                          model="0.6B", model_sha256=digest)
    assert seen == list(questions.values())
    assert result["coverage"] == result["total"] == 12
    assert samples == [*range(11), *range(10, 21)]
    with (tmp_path / "pilot.lock").open() as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_private_guard_redaction(monkeypatch, capsys):
    from io import BytesIO
    from unittest.mock import Mock

    text = "  Bí  mật 🌿 e\u0301\t\n\n"
    child = Mock(pid=123, returncode=-9, stdout=BytesIO(text.encode()), stderr=BytesIO(text.encode()))
    child.stdout.fileno = child.stderr.fileno = lambda: 1
    child.poll.return_value = None
    channels = []

    def spawn(cmd, **opts):
        assert text not in repr((cmd, opts))
        channels.append(opts["stdin"])
        assert channels[0].read() == text.encode()
        return child

    sample = dict(load=2, available=5000, pressure=1, swap=0)
    monkeypatch.setattr(r.p.subprocess, "Popen", spawn)
    monkeypatch.setattr(r.p.os, "set_blocking", Mock())
    monkeypatch.setattr(r.p, "task_info", lambda pid: r.p.TaskInfo(resident=1000 << 20))
    monkeypatch.setattr(r.p, "sample", sample.copy)
    stats = {}
    with pytest.raises(RuntimeError, match="^rss$"):
        r.p.run("dummy", "dummy", text, [], sample.copy(), stats,
                private_profile="restricted", enforce=r.RunGuard(0))
    assert "Bí" not in repr((stats, capsys.readouterr()))
    assert channels[0].closed and child.stdout.closed and child.stderr.closed
    child.kill.assert_called_once()
    child.wait.assert_called_once()
