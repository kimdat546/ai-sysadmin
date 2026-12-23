"""Synthetic questions and labels. Never use the project's held-out directory."""
import hashlib
import json
import os
import stat

import pytest

from evaluations import blind_runner as r, transport_tokens as t

LABEL = {"decision": "yes", "value": 1, "refs": [1], "executed": False}
PIN = hashlib.sha256(b"fake weights").hexdigest()


@pytest.fixture
def toy(tmp_path, monkeypatch):
    root = tmp_path / "toy"
    root.mkdir()
    keys = [f"{i:016x}" for i in range(12)]
    qs = {key: {"question": f"Câu {i} a\u0306?", "facts": ["Một."]} for i, key in enumerate(keys)}
    families = {key: "toy-" + chr(97 + i) for i, key in enumerate(keys)}
    lock = {}
    for name, data in zip(r.h.FILES, (qs, families, dict.fromkeys(keys, LABEL))):
        raw = json.dumps(data, ensure_ascii=False).encode()
        (root / (name + ".json")).write_bytes(raw)
        lock[name] = hashlib.sha256(raw).hexdigest()
    raw = json.dumps(lock).encode()
    (root / "lock.json").write_bytes(raw)
    (tmp_path / "pilot.lock").touch()
    (tmp_path / "other.gguf").write_bytes(b"fake weights")
    monkeypatch.setattr(r.h, "ROOT", root)
    monkeypatch.setattr(r.p, "ROOT", tmp_path)
    monkeypatch.setattr(r.p, "HASHES", {})
    monkeypatch.setattr(r.p, "MODELS", {"alternative": ("other.gguf", PIN)})
    monkeypatch.setattr(r.sys, "platform", "darwin")
    monkeypatch.setattr(r.sys, "version_info", (3, 12, 13))
    monkeypatch.setattr(r, "window", lambda g: {})
    return root, hashlib.sha256(raw).digest(), qs


def call(digest, pin=PIN):
    return r.locked_run(0, digest, model="alternative", model_sha256=pin)


def fake_tools(monkeypatch, trace_ids):
    calls = []

    def run(model, tool, text, flags, base, stats, context, **opts):
        assert model.name == "other.gguf" and opts["enforce"] and context == 2048
        assert opts["fd_source"] == (tool == "llama-completion")
        assert ('(literal "/dev/fd/0")' in opts["private_profile"]) == opts["fd_source"]
        calls.append((tool, opts["public_trace"], text == t.TEXT))
        if opts["public_trace"]:
            assert text == t.TEXT and flags[:2] == ("-n", "0")
            return trace_ids
        if tool == "llama-tokenize":
            return "[3,1,2]"
        assert text != t.TEXT and flags == r.FLAGS and "--verbose-prompt" not in flags
        return json.dumps(LABEL)

    monkeypatch.setattr(r, "profile", lambda *args: "(deny default)")
    monkeypatch.setattr(r.p, "run", run)
    return calls


@pytest.mark.parametrize("model", ["0.6B", "1.7B"])
def test_no_repack_completion_argv_for_probe_and_generation(monkeypatch, tmp_path, model):
    commands = []
    compile_command = r.p.run
    sample = dict(load=1, pressure=1, available=9000, swap=0)
    guard = r.RunGuard(0)

    class Captured(Exception):
        pass

    def capture(command, **kwargs):
        commands.append(command)
        raise Captured

    def simulated_result(*args, **kwargs):
        # Build the real argv; intercept at spawn, before any binary runs.
        with pytest.raises(Captured):
            compile_command(*args, **kwargs)
        if args[1] == "llama-tokenize":
            return "[3,1,2]"
        return [3, 1, 2] if kwargs["public_trace"] else "{}"

    monkeypatch.setattr(r, "profile", lambda *_: "(deny default)")
    monkeypatch.setattr(r.p, "sample", sample.copy)
    monkeypatch.setattr(r.p.subprocess, "Popen", capture)
    monkeypatch.setattr(r.p, "run", simulated_result)
    weights = tmp_path / r.p.MODELS[model][0]
    assert t.compare(weights, sample.copy(), guard) == 3
    assert r.infer({"question": "Một?", "facts": ["Một."]}, sample.copy(), guard, weights) == "{}"
    assert [cmd[3] for cmd in commands] == [
        str(r.p.BIN / name) for name in ("llama-tokenize", "llama-completion") * 2]
    assert [cmd.count("--no-repack") for cmd in commands] == [0, 1, 0, 1]


def test_process_boundary_and_missing_labels(toy, monkeypatch):
    root, lock, qs = toy
    labels = root / "labels.json"
    labels.unlink()  # stricter than chmod: unreadable even as root
    names = []
    original_read = r.h.read
    pid = os.getpid()

    def generation_read(path, name):
        names.append(name)
        assert os.getpid() == pid and name in ("questions", "lock")
        return original_read(path, name)

    monkeypatch.setattr(r.h, "read", generation_read)
    calls = fake_tools(monkeypatch, [3, 1, 2])
    with pytest.raises(ValueError):  # distinct scorer, only after final seal
        call(lock)
    assert names == ["lock", "questions"]
    assert calls.count(("llama-completion", False, False)) == 12
    dest = root / "attempt-v1"
    assert len(json.loads((dest / "batch").read_bytes())) == len(qs)
    assert (dest / "scoring").read_bytes() == (dest / "seal").read_bytes()
    with pytest.raises(FileExistsError):
        call(lock)


@pytest.mark.parametrize("failure", [
    "token", "truncated", "guard1", "guard2", "lock", "preflight", "model", "weights", "binary",
])
def test_gate_does_not_spend_attempt(toy, monkeypatch, failure):
    root, lock, _ = toy
    calls = fake_tools(monkeypatch, [3, 2, 1] if failure == "token" else [3, 1, 2])
    if failure == "truncated":
        original = r.p.run

        def truncated(*args, **kwargs):
            result = original(*args, **kwargs)
            if kwargs["public_trace"]:
                return t.completion_ids(b"number of tokens in prompt = 2\n1 -> 'x'")
            return result

        monkeypatch.setattr(r.p, "run", truncated)
    if failure.startswith("guard"):
        steps = []

        def guard_window(guard):
            steps.append(True)
            if failure == f"guard{len(steps)}":
                raise RuntimeError("synthetic guard")
            return {}

        monkeypatch.setattr(r, "window", guard_window)
    if failure == "preflight":
        (root / "families.json").write_bytes(b"{}")
    if failure == "weights":
        (root.parent / "other.gguf").write_bytes(b"wrong")
    if failure == "binary":
        exe = root.parent / "llama-completion"
        exe.write_bytes(b"wrong binary")
        monkeypatch.setattr(r.p, "HASHES", {exe: "0" * 64})
    with pytest.raises((ValueError, RuntimeError)):
        call(bytes(32) if failure == "lock" else lock, "0"*64 if failure == "model" else PIN)
    assert not any(not public for _, _, public in calls)
    assert not (root / "attempt-v1").exists()


def test_existing_attempt_short_circuits(toy, monkeypatch):
    root, lock, _ = toy
    (root / "attempt-v1").mkdir()
    monkeypatch.setattr(r, "isolated", lambda *a: pytest.fail("preflight after reservation"))
    with pytest.raises(FileExistsError):
        call(lock)


@pytest.mark.parametrize("failed_tool", ["llama-tokenize", "llama-completion"])
def test_first_private_worker_spends_attempt(toy, monkeypatch, failed_tool):
    root, lock, _ = toy
    directory = root / "attempt-v1"
    synced = []
    sync = r.sync_dir

    def sync_record(path):
        sync(path)
        synced.append(path)

    monkeypatch.setattr(r, "sync_dir", sync_record)
    calls = fake_tools(monkeypatch, [3, 1, 2])
    ordinary = r.p.run

    def interrupted(model, tool, text, *args, **opts):
        out = ordinary(model, tool, text, *args, **opts)
        if text == t.TEXT:
            assert not directory.exists() and not synced
        else:
            assert directory.is_dir() and root in synced
            if tool == failed_tool:
                raise RuntimeError("synthetic worker stop")
        return out

    monkeypatch.setattr(r.p, "run", interrupted)
    with pytest.raises(RuntimeError, match="synthetic worker stop"):
        call(lock)
    private = [tool for tool, _, public in calls if not public]
    assert private == (["llama-tokenize"] if failed_tool == "llama-tokenize" else
                       ["llama-tokenize", "llama-completion"])
    assert directory.is_dir() and not list(directory.iterdir())
    count = len(calls)
    with pytest.raises(FileExistsError):
        call(lock)
    assert len(calls) == count


@pytest.mark.parametrize("fault", ["missing", "batch", "seal", "both", "lock", "ok", "empty"])
def test_scoring_opens_labels_only_after_seal(toy, monkeypatch, fault):
    root, lock, qs = toy
    dest = root / "attempt-v1"
    dest.mkdir()
    outputs = iter([""] * 12 if fault == "empty" else [json.dumps(LABEL), "broken"] + [""] * 10)
    digest = r.seal_outputs(dest, qs, lambda q: next(outputs))
    if fault == "missing":
        (dest / "seal").unlink()
    if fault in ("batch", "both"):
        (dest / "batch").write_bytes(b"{}")
    if fault in ("seal", "both"):
        (dest / "seal").write_bytes(hashlib.sha256(b"{}").digest())
    reads = []
    original = r.h.read

    def observed(path, name):
        if name == "labels":
            assert (dest / "scoring").read_bytes() == digest
        reads.append(name)
        return original(path, name)

    monkeypatch.setattr(r.h, "read", observed)
    if fault in ("ok", "empty"):
        result = r._score(root, dest, lock, digest)
        assert result["total"] == 12
        if fault == "ok":
            assert result["coverage"] == 2 and result["passed"] == 1 and "labels" in reads
        else:
            assert result["coverage"] == 0 and result["score"] is None and "labels" not in reads
        with pytest.raises(FileExistsError):
            r._score(root, dest, lock, digest)
    else:
        with pytest.raises((OSError, ValueError)):
            r._score(root, dest, bytes(32) if fault == "lock" else lock, digest)
        assert "labels" not in reads


@pytest.mark.parametrize("trace", [b"unknown", b"number of tokens in prompt = 2\n1 -> 'x'",
                                   b"number of tokens in prompt = 1\n"*2])
def test_no_partial_token_evidence(trace):
    with pytest.raises((ValueError, RuntimeError)):
        t.completion_ids(trace)


@pytest.mark.parametrize("mode", ["ok", "short", "fail"])
def test_sample_bytes_in_real_pipe_only(tmp_path, monkeypatch, capsys, mode):
    """Actual fresh child + fd; replace Mac process measurements and sandbox wrapper, not I/O."""
    import subprocess
    import sys
    from types import SimpleNamespace

    frame = r.blind.frame({"question": "PrivateMARK a\u0306?", "facts": ["  Hai  phần."]})
    digest = hashlib.sha256(frame.encode()).hexdigest()
    real_spawn = subprocess.Popen
    seen = []
    child_code = """
import os, sys, hashlib
data = open('/dev/fd/0', 'rb').read()
print(hashlib.sha256(data).hexdigest())
sys.stderr.buffer.write(('Read %d bytes from binary file /dev/fd/0\\n' %
                         (len(data) - int(sys.argv[1] == 'short'))).encode())
sys.stderr.buffer.write(data)
sys.exit(1 if sys.argv[1] == 'fail' else 0)
"""

    def spawn(cmd, **opts):
        assert ["--binary-file", "/dev/fd/0"] == cmd[cmd.index("--binary-file"):][:2]
        assert "--stdin" not in cmd and frame not in repr(cmd) and "PrivateMARK" not in repr(opts)
        assert opts["env"] == r.p.ENV and stat.S_ISFIFO(os.fstat(opts["stdin"].fileno()).st_mode)
        proc = real_spawn([sys.executable, "-B", "-c", child_code, mode], **opts)
        seen.append((proc, opts["stdin"]))
        return proc

    monkeypatch.setattr(r.p, "ROOT", tmp_path)
    monkeypatch.setattr(r.p, "sample", lambda: dict(load=1, pressure=1, available=9000, swap=0))
    monkeypatch.setattr(r.p, "task_info", lambda _: SimpleNamespace(
        resident=0, total_user=0, total_system=0, threads=1, running=1))
    monkeypatch.setattr(r.p.subprocess, "Popen", spawn)
    stats = {}
    params = ("fake", "llama-completion", frame, r.FLAGS, r.p.sample(), stats)
    opts = dict(private_profile="synthetic", enforce=r.RunGuard(0), fd_source=True)
    if mode == "ok":
        assert r.p.run(*params, **opts) == digest
    else:
        with pytest.raises(RuntimeError, match="^private (pipe receipt missing|worker failed)$"):
            r.p.run(*params, **opts)
    proc, pipe = seen[0]
    assert pipe.closed and proc.stdout.closed and proc.stderr.closed and proc.returncode is not None
    assert "PrivateMARK" not in repr(stats) and capsys.readouterr() == ("", "")
    assert list(tmp_path.iterdir()) == []
