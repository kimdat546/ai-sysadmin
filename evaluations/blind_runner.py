"""Trusted offline coordinator. No CLI until independent review and transport verification."""
import fcntl
import hashlib
import json
import os
import sys
import time

from evaluations import blind, heldout as h, pilot as p
from evaluations.mac_guard import RunGuard

FLAGS = ("-n", "96", "-b", "64", "-ub", "64", "--seed", "42", "--temp", "0",
         "--no-warmup", "--no-kv-offload", "--no-op-offload", "--no-context-shift",
         "--no-conversation", "--no-display-prompt", "--simple-io", "--perf")


def profile(binary, model):
    exe, weights = (json.dumps(str(path.resolve(strict=True))) for path in (binary, model))
    libraries = []
    if binary in p.HASHES:
        libs = ["libomp/lib/libomp.dylib", "llama.cpp/lib/libllama.1.dylib", "llama.cpp/lib/libllama-common.1.dylib",
                "ggml/lib/libggml.1.dylib", "ggml/lib/libggml-base.1.dylib",
                "openssl@4/lib/libssl.4.dylib", "openssl@4/lib/libcrypto.4.dylib",
                "ggml/libexec/libggml-cpu-apple_m4.so"]
        if binary.name == "llama-completion":
            libs.append("llama.cpp/lib/libllama-completion-impl.dylib")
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
"""


def infer(prompt, base, guard, model):
    text = blind.frame(prompt)

    def phase(tool, flags):
        return p.run(model, tool, text, flags, base, {}, 2048,
                     private_profile=profile(p.BIN / tool, model), enforce=guard)

    p.count(phase("llama-tokenize", ["--ids"]), 2048)
    return phase("llama-completion", FLAGS).strip().removesuffix("[end of text]").strip()


def write_new(path, data):
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def batch(directory, questions, predict, reload_labels):
    # An interrupted directory also consumes the attempt. Never resume or overwrite.
    directory.mkdir(mode=0o700)
    outputs = {}
    for key, prompt in questions.items():
        outputs[key] = predict(prompt)
        write_new(directory / str(len(outputs)), outputs[key].encode())
    raw = json.dumps(outputs, ensure_ascii=False).encode()
    path = directory / "batch"
    write_new(path, raw)
    digest = hashlib.sha256(raw).digest()
    write_new(directory / "seal", digest)
    saved = path.read_bytes()
    h.require(hashlib.sha256(saved).digest() == digest)
    answers = {}
    coverage = 0
    for key, output in h.parse(saved).items():
        if output:
            coverage += 1
            try:
                answers[key] = h.parse(output)
            except ValueError:
                pass  # Malformed output stays absent in the fixed denominator.
    if not coverage:
        return dict(coverage=0, total=len(questions), score=None)
    write_new(directory / "scoring", digest)
    return dict(coverage=coverage, **h.grade(reload_labels(), answers))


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


def locked_run(recovered_swap, reviewed_lock_digest):
    """Internal only. Caller must verify independent review, idle, probe and recovery."""
    h.require(sys.version_info[:3] == (3, 12, 13) and sys.platform == "darwin")
    h.require((p.CONTEXT, p.RESERVE) == (2048, 256))
    name, expected = p.MODELS["0.6B"]
    model = p.ROOT / name
    guard = RunGuard(recovered_swap)

    def load():
        h.require(hashlib.sha256(h.read(h.ROOT, "lock")).digest() == reviewed_lock_digest)
        return h.load(h.ROOT)

    with (p.ROOT / "pilot.lock").open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        h.require(not (h.ROOT / "answers.json").exists())
        questions, families, _ = load()
        del _
        h.require(blind.check(questions, families) == 12)
        window(guard)
        for path, digest in (p.HASHES | {model: expected}).items():
            with path.open("rb") as stream:
                h.require(hashlib.file_digest(stream, "sha256").hexdigest() == digest)
        base = window(guard)
        return batch(h.ROOT / "attempt-v1", questions,
                     lambda prompt: infer(prompt, base, guard, model), lambda: load()[2])
