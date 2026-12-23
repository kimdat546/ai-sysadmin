"""Trusted offline coordinator. No CLI until independent review and transport verification."""
import fcntl
import hashlib
import json
import math
import multiprocessing
import os
import sys
import time

from evaluations import blind, heldout as h, pilot as p
from evaluations.mac_guard import RunGuard

FLAGS = ("-n", "96", "-b", "64", "-ub", "64", "--seed", "42", "--temp", "0",
         "--no-warmup", "--no-kv-offload", "--no-op-offload", "--no-context-shift",
         "--no-conversation", "--no-display-prompt", "--simple-io", "--perf", "--no-repack")


def profile(binary, model):
    exe, weights = (json.dumps(str(path.resolve(strict=True))) for path in (binary, model))
    libraries = []
    discovery = ""
    if binary in p.HASHES:
        libs = ["libomp/lib/libomp.dylib", "llama.cpp/lib/libllama.1.dylib", "llama.cpp/lib/libllama-common.1.dylib",
                "ggml/lib/libggml.1.dylib", "ggml/lib/libggml-base.1.dylib",
                "openssl@4/lib/libssl.4.dylib", "openssl@4/lib/libcrypto.4.dylib",
                "ggml/libexec/libggml-cpu-apple_m4.so"]
        if binary.name == "llama-completion":
            libs.append("llama.cpp/lib/libllama-completion-impl.dylib")
            # ggml enumerates this directory before opening the pinned M4 backend.
            directory = (p.BIN.parent / "opt/ggml/libexec").resolve(strict=True)
            discovery = f"(allow file-read-data (literal {json.dumps(str(directory))}))\n"
        for name in libs:
            path = (p.BIN.parent / "opt" / name).resolve(strict=True)
            libraries.append(f"(literal {json.dumps(str(path))})")
    return f"""(version 1)
(deny default)
(import "dyld-support.sb")
(deny network* file-write* process-fork)
(allow process-exec (literal {exe}))
(allow sysctl-read)
(allow file-read-metadata (subpath "/opt/homebrew"))
(allow file-read* file-map-executable
    (literal {exe}) {" ".join(libraries)}
    (subpath "/usr/lib") (subpath "/System/Library"))
(allow file-read* (literal {weights}))
{discovery}"""


def worker(model, text, base, guard, tool, flags, *, public_trace=False):
    policy = profile(p.BIN / tool, model)
    fd = tool == "llama-completion"
    if fd:
        policy += '(allow file-read* (literal "/dev/fd/0"))'
    return p.run(model, tool, text, flags, base, {}, 2048,
                 private_profile=policy, enforce=guard, fd_source=fd, public_trace=public_trace)


def infer(prompt, base, guard, model):
    text = blind.frame(prompt)

    def phase(tool, flags):
        return worker(model, text, base, guard, tool, flags)

    p.count(phase("llama-tokenize", ["--ids"]), 2048)
    return phase("llama-completion", FLAGS).strip().removesuffix("[end of text]").strip()


def write_new(path, data):
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def seal_outputs(directory, questions, predict):
    outputs = {}
    for key, prompt in questions.items():
        outputs[key] = predict(prompt)
        write_new(directory / str(len(outputs)), outputs[key].encode())
    raw = json.dumps(outputs, ensure_ascii=False).encode()
    h.require(len(raw) <= h.LIMIT)
    write_new(directory / "batch", raw)
    digest = hashlib.sha256(raw).digest()
    write_new(directory / "seal", digest)
    sync_dir(directory)
    return digest


def sync_dir(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _preflight(root, lock_digest):
    # This short-lived process may read family metadata, never labels.
    lock = h.manifest(root, lock_digest)
    questions, families = (h.member(root, lock, name) for name in ("questions", "families"))
    h.validate_families(questions, families)
    h.require(blind.check(questions, families) == 12)
    return True


def _score(root, directory, lock_digest, expected_seal):
    # expected_seal arrives from the completed generation process, not the disk.
    lock = h.manifest(root, lock_digest)
    with (directory / "batch").open("rb") as stream:
        raw = stream.read(h.LIMIT + 1)
    with (directory / "seal").open("rb") as stream:
        h.require(stream.read(33) == hashlib.sha256(raw).digest() == expected_seal)
    outputs = h.parse(raw)
    questions = h.member(root, lock, "questions")
    h.require(isinstance(outputs, dict) and outputs.keys() == questions.keys()
              and len(outputs) == 12 and all(type(v) is str for v in outputs.values()))
    write_new(directory / "scoring", expected_seal)
    sync_dir(directory)
    answers, coverage = {}, 0
    for key, output in outputs.items():
        if output:
            coverage += 1
            try:
                answers[key] = h.parse(output)
            except ValueError:
                pass  # Malformed output remains absent from the fixed denominator.
    if not coverage:
        return dict(coverage=0, total=12, score=None)
    families, labels = (h.member(root, lock, name) for name in ("families", "labels"))
    h.validate(questions, families, labels)
    return dict(coverage=coverage, **h.grade(labels, answers))


def _child(channel, fn, args):
    try:
        channel.send(fn(*args))
    except Exception:
        channel.send(None)  # Never forward data, paths, stderr or exception text.
    finally:
        channel.close()


def isolated(fn, *args):
    # Fresh interpreter; do not fork a process that might already contain labels.
    ctx = multiprocessing.get_context("spawn")
    reader, writer = ctx.Pipe(duplex=False)
    child = ctx.Process(target=_child, args=(writer, fn, args))
    try:
        child.start()
        writer.close()
        h.require(reader.poll(30))
        result = reader.recv()
        child.join(5)
        h.require(child.exitcode == 0 and result is not None)
        return result
    finally:
        writer.close()
        reader.close()
        if child.pid is not None:
            if child.is_alive():
                child.kill()
            child.join()
            child.close()


def window(guard):
    start = time.monotonic()
    base = p.sample()
    guard(base, base, 0, 0)
    first = time.monotonic()
    for _ in range(10):
        time.sleep(1)
        current = p.sample()
        guard(base, current, 0, time.monotonic() - start)
    h.require(time.monotonic() - first >= 10)
    return current


def pinned_model(name, expected):
    h.require(name in p.MODELS and expected == p.MODELS[name][1])
    model = p.ROOT / p.MODELS[name][0]
    for path, digest in (p.HASHES | {model: expected}).items():
        with path.open("rb") as stream:
            h.require(hashlib.file_digest(stream, "sha256").hexdigest() == digest)
    return model


def locked_run(recovered_swap, reviewed_lock_digest, *, model, model_sha256):
    """Owner's guarded wrapper only. No private CLI or resumption entry point."""
    from evaluations.transport_tokens import compare

    h.require(sys.version_info[:3] == (3, 12, 13) and sys.platform == "darwin")
    h.require((p.CONTEXT, p.RESERVE) == (2048, 256))
    h.require(isinstance(reviewed_lock_digest, bytes) and len(reviewed_lock_digest) == 32)
    h.require(math.isfinite(recovered_swap) and recovered_swap >= 0)
    guard = RunGuard(recovered_swap)
    with (p.ROOT / "pilot.lock").open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        h.require(not (h.ROOT / "answers.json").exists())
        # Check under the pilot lock before any gate or worker, including public ones.
        directory = h.ROOT / "attempt-v1"
        try:
            directory.lstat()
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError("blind attempt already used")
        isolated(_preflight, h.ROOT, reviewed_lock_digest)
        manifest = h.manifest(h.ROOT, reviewed_lock_digest)
        questions = h.member(h.ROOT, manifest, "questions")
        window(guard)
        weights = pinned_model(model, model_sha256)
        base = window(guard)
        compare(weights, base, guard)  # public only; no prediction on mismatch
        # The next operation can pass the first private frame to the tokenizer.
        # mkdir is exclusive even if another writer ignored the advisory lock.
        directory.mkdir(mode=0o700)
        sync_dir(h.ROOT)
        digest = seal_outputs(directory, questions, lambda q: infer(q, base, guard, weights))
        return isolated(_score, h.ROOT, directory, reviewed_lock_digest, digest)
