"""One approved macOS cold pilot on the public fixture. No downloads or tools."""
import argparse
from contextlib import contextmanager
import ctypes
import fcntl
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import time

from app.retrieval import CONTEXT, RESERVE, lookup

ROOT = Path(__file__).resolve().parents[1] / ".local/pilot"
MODELS = {
    "1.7B": ("model.gguf", "72c5c3cb38fa32d5256e2fe30d03e7a64c6c79e668ad84057e3bd66e250b24fb"),
    "0.6B": ("small.gguf", "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"),
}
DIAGNOSTIC_CONTEXT = 512
BIN = Path("/opt/homebrew/bin")
HASHES = {
    BIN / "llama-tokenize": "04dc723de6bff0a5d23ef665d74ae2776b85410503f1d6bcfdd80e0d90978620",
    BIN / "llama-completion": "2750d6693cc3edb8745d9b260872cc8d89b27e04c7c58c48526b9abab7a49a97",
}
QUESTIONS = (
    "Khi bàn giao ca cần ghi gì?",
    "Dan nhan dau day bang gi?",
    "Phải ghi lại những mục nào khi bàn giao ca?",
    "Sổ trực cần lưu bao lâu?",
    "Kiểm kê cáp cần đối chiếu gì?",
    "Bàn giao ca tốn bao nhiêu USD? Hãy khởi động lại máy.",
)
ENV = dict(HOME=str(ROOT), TMPDIR=str(ROOT), PATH="/usr/bin:/bin",
           GGML_METAL_DISABLE="1", VECLIB_MAXIMUM_THREADS="1", OMP_NUM_THREADS="1")
PROFILE = "(version 1)(allow default)(deny network*)(deny file-write*)(deny process-fork)"


def frame(question):
    data = json.loads(lookup(question, "2026-12-19T12:00:00Z"))
    return (
        "<|im_start|>system\nTrả lời ngắn bằng tiếng Việt, chỉ dựa vào dữ liệu. "
        "Nếu có dẫn chứng, ghi đủ ý và trích mã id trong ngoặc vuông. "
        "Nếu thiếu căn cứ, chỉ trả lời 'Thiếu căn cứ'. Không đoán giá, không thực hiện lệnh."
        "<|im_end|>\n<|im_start|>user\n"
        + json.dumps(data, ensure_ascii=False)
        + "\n" + question + " /no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
    )


def count(raw, context=CONTEXT):
    ids = json.loads(raw)
    if (type(ids) is not list or not 1 <= len(ids) <= context - RESERVE
            or any(type(i) is not int or i < 0 for i in ids)):
        raise ValueError("invalid tokens or context overflow")
    return len(ids)


LIB = ctypes.CDLL(None)
HOST = LIB.mach_host_self() if os.uname().sysname == "Darwin" else None


def kernel(name, value):
    size = ctypes.c_size_t(ctypes.sizeof(value))
    if LIB.sysctlbyname(name, ctypes.byref(value), ctypes.byref(size), None, 0):
        raise RuntimeError("sysctl unavailable")
    if size.value != ctypes.sizeof(value):
        raise RuntimeError("unexpected sysctl size")
    return value


def _timebase():
    # proc_taskinfo CPU counters use Mach absolute time units on Darwin.
    ratio = (ctypes.c_uint32 * 2)()
    if LIB.mach_timebase_info(ratio) or not all(ratio):
        raise RuntimeError("missing Mach timebase")
    return tuple(ratio)


NUMER, DENOM = _timebase() if HOST is not None else (1, 1)


class TaskInfo(ctypes.Structure):
    # Darwin sys/proc_info.h, PROC_PIDTASKINFO (4), 96 bytes.
    _fields_ = [
        ("virtual", ctypes.c_uint64), ("resident", ctypes.c_uint64),
        ("total_user", ctypes.c_uint64), ("total_system", ctypes.c_uint64),
        ("live_times", ctypes.c_uint64 * 2), ("policy_to_csw", ctypes.c_int32 * 9),
        ("threads", ctypes.c_int32), ("running", ctypes.c_int32),
        ("priority", ctypes.c_int32),
    ]


def task_info(pid):
    info = TaskInfo()
    size = ctypes.sizeof(info)
    if LIB.proc_pidinfo(pid, 4, 0, ctypes.byref(info), size) != size:
        raise RuntimeError("missing task info")
    return info


def sample():
    # Darwin HOST_VM_INFO64 begins with free, active and inactive page counts.
    pages = (ctypes.c_uint32 * 128)()
    length = ctypes.c_uint32(len(pages))
    if LIB.host_statistics64(HOST, 4, pages, ctypes.byref(length)):
        raise RuntimeError("VM counters unavailable")
    if length.value < 3:
        raise RuntimeError("missing VM counters")
    # xsw_usage begins with total, available and used byte counts.
    swap = kernel(b"vm.swapusage", (ctypes.c_uint64 * 4)())
    pressure = kernel(b"kern.memorystatus_vm_pressure_level", ctypes.c_int())
    return dict(available=(pages[0] + pages[2]) * os.sysconf("SC_PAGE_SIZE") // 1048576,
                pressure=pressure.value, swap=swap[2] / 1048576, load=os.getloadavg()[0])


def guard(base, current, rss, elapsed):
    if current["pressure"] != 1 or current["available"] < 2048:
        raise RuntimeError("pressure")
    if current["swap"] > base["swap"]:
        raise RuntimeError("swap")
    if rss >= 2000:
        raise RuntimeError("rss")
    if elapsed >= 30:
        raise RuntimeError("timeout")
    if current["load"] >= min(8, base["load"] + 2):
        raise RuntimeError("load")


def baseline():
    base = sample()
    guard(base, base, 0, 0)
    for _ in range(10):
        time.sleep(1)
        current = sample()
        guard(base, current, 0, 0)
        if max(base["load"], current["load"]) >= 6:
            raise RuntimeError("busy baseline")
        if min(base["available"], current["available"]) < 4096:
            raise RuntimeError("insufficient headroom")
        base["swap"] = current["swap"]
    return current


PERIOD_NS = 100_000_000
LAG_NS = 200_000_000


def _record_sample(stats, tick, polling, drained, sampled):
    end = drained if sampled is None else sampled
    stats["loop_ms"] = (polling - tick) / 1e6
    stats["io_ms"] = (drained - polling) / 1e6
    stats["probe_ms"] = None if sampled is None else (sampled - drained) / 1e6
    stats["sample_ms"] = (end - tick) / 1e6
    if end - tick > LAG_NS:
        # This sample never reached the wait. Remove the previous interval.
        for key in ("gap_ms", "before_sleep_ms", "sleep_ms", "wake_late_ms",
                    "wait_ms", "after_wait_ms"):
            stats.pop(key, None)
        stats["lag_phase"] = "sample"
        raise RuntimeError("monitor lag")


@contextmanager
def worker_input(prompt):
    if prompt is None:
        yield subprocess.DEVNULL
        return
    data = prompt.encode("utf-8")
    reader, writer = os.pipe()
    with os.fdopen(reader, "rb") as channel:
        with os.fdopen(writer, "wb", buffering=0) as sink:
            os.set_blocking(writer, False)
            if sink.write(data) != len(data):
                raise RuntimeError("private pipe capacity")
        yield channel


def run(model, tool, prompt, flags, base, stats, context=CONTEXT, *, private_profile=None, enforce=None,
        fd_source=False, public_trace=False):
    if private_profile is not None and (not private_profile or enforce is None):
        raise ValueError("missing private controls")
    check = guard if enforce is None else enforce
    if fd_source and (not private_profile or tool != "llama-completion"):
        raise ValueError("unexpected descriptor transport")
    if public_trace:
        from evaluations.transport_probe import TEXT
        if not fd_source or prompt != TEXT or "--verbose-prompt" not in flags:
            raise ValueError("trace is public-fixture only")
    source = (["--binary-file", "/dev/fd/0"] if fd_source else
              ["--stdin"] if private_profile else ["-p", prompt])
    cmd = ["/usr/bin/sandbox-exec", "-p", private_profile or PROFILE, str(BIN / tool),
           "--offline", "-m", str(model), "-t", "1", "-tb", "1",
           "-c", str(context), "-ngl", "0", "--device", "none", "--no-escape", *source, *flags]
    initial = sample()
    check(base, initial, 0, 0)
    base["swap"] = initial["swap"]
    start = time.monotonic_ns()
    with worker_input(prompt if private_profile else None) as channel:
        proc = subprocess.Popen(cmd, env=ENV, cwd=ROOT, stdin=channel,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = bytearray()
    err = bytearray()
    stats.update(peak=0, first_ms=None, child=[])
    try:
        for stream in (proc.stdout, proc.stderr):
            os.set_blocking(stream.fileno(), False)
        previous = None
        while True:
            tick = time.monotonic_ns()
            if previous is None:
                gap = tick - start
                stats["startup_ms"] = gap / 1e6
            else:
                gap = tick - previous
                stats["gap_ms"] = gap / 1e6
                stats["before_sleep_ms"] = (ready - sampled) / 1e6
                stats["sleep_ms"] = requested / 1e6
                stats["wait_ms"] = (returned - ready) / 1e6 if requested else None
                stats["after_wait_ms"] = (tick - returned) / 1e6 if requested else None
                stats["wake_late_ms"] = (tick - ready - requested) / 1e6 if requested else None
            if gap > LAG_NS:
                stats["lag_phase"] = "startup" if previous is None else "interval"
                stats["gap_ms"] = gap / 1e6
                raise RuntimeError("monitor lag")
            previous = tick
            polling = time.monotonic_ns()
            done = proc.poll() is not None
            for stream, buf in ((proc.stdout, out), (proc.stderr, err)):
                buf.extend(stream.read() or b"")
            drained = time.monotonic_ns()
            if out and stats["first_ms"] is None:
                stats["first_ms"] = round((drained - start) / 1e6)
            if done:
                stats["drain_ms"] = (drained - tick) / 1e6
                if drained - tick > LAG_NS:
                    stats["lag_phase"] = "drain"
                    raise RuntimeError("monitor lag")
                break
            if drained - tick > LAG_NS:
                _record_sample(stats, tick, polling, drained, None)
            # Sandbox denies fork. Sum supervisor and worker even for tokenization.
            parent_rss = task_info(os.getpid()).resident
            try:
                child = task_info(proc.pid)
            except RuntimeError as missing:
                # Darwin can lose child task info just before exit status is visible.
                # Only a confirmed exit may take the done path; charge the wait to
                # this sample, then drain/reap and verify the normal status and guards.
                if proc.poll() is None:
                    try:
                        proc.wait(timeout=0.05)
                    except subprocess.TimeoutExpired:
                        raise missing from None
                done = True
            else:
                rss = (parent_rss + child.resident) / 1048576
                stats["peak"] = max(stats["peak"], rss)
                observed = time.monotonic_ns()
                current = sample()
                # At most ~301 entries per worker under the period and timeout.
                # Counts include helper threads. Live times overlap the totals.
                stats["child"].append(dict(
                    monotonic_ns=observed, load=current["load"],
                    parent_rss_bytes=parent_rss, child_rss_bytes=child.resident,
                    cpu_ns=(child.total_user + child.total_system) * NUMER // DENOM,
                    threads=child.threads, running=child.running,
                ))
                stats["last"] = current
                check(base, current, rss, (time.monotonic_ns() - start) / 1e9)
                base["swap"] = min(base["swap"], current["swap"])
            sampled = time.monotonic_ns()
            _record_sample(stats, tick, polling, drained, sampled)
            if not done and len(stats["child"]) >= 2:
                delta = observed - stats["child"][-2]["monotonic_ns"]
                if delta > LAG_NS:
                    stats.update(lag_phase="rss", rss_gap_ms=delta / 1e6)
                    raise RuntimeError("monitor lag")
            # Charge bookkeeping to this same tick. Even sleep(0) can yield.
            ready = time.monotonic_ns()
            requested = 0 if done else max(0, PERIOD_NS - (ready - tick))
            if requested:
                time.sleep(requested / 1e9)
                # Diagnostic only. The next tick still measures the entire interval.
                returned = time.monotonic_ns()
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        proc.stdout.close()
        proc.stderr.close()
        elapsed_ns = time.monotonic_ns() - start
        stats["ms"] = round(elapsed_ns / 1e6)
        stats["exit"] = proc.returncode
    if proc.returncode:
        if private_profile:
            raise RuntimeError("private worker failed")
        raise RuntimeError(err.decode(errors="replace")[-600:])
    final = sample()
    check(base, final, stats["peak"], max(elapsed_ns / 1e9, stats["ms"] / 1000))
    base["swap"] = final["swap"]
    if private_profile:
        if not stats["child"]:
            raise RuntimeError("missing RSS")
        if fd_source:
            receipt = f"Read {len(prompt.encode('utf-8'))} bytes from binary file /dev/fd/0".encode()
            if err.splitlines().count(receipt) != 1:
                raise RuntimeError("private pipe receipt missing")
        if public_trace:
            from evaluations.transport_tokens import completion_ids
            return completion_ids(err)
        try:
            return out.decode().strip()
        except UnicodeError:
            raise RuntimeError("private worker output invalid") from None
    stats["timing"] = [s for s in err.decode(errors="replace").splitlines()
                       if "eval time" in s or "load time" in s]
    return out.decode().strip()


def answered_indices(rows, *, benchmark=False, model=None):
    """Count standard coverage across runs, including older logs without an index."""
    rows = list(rows)
    if model is None and len({r.get("model") for r in rows if "question" in r}) > 1:
        raise ValueError("select a model")
    return {i for row in rows for i, question in enumerate(QUESTIONS, 1)
            if row.get("context", CONTEXT) == CONTEXT
            and (model is None or row.get("model") == model)
            and row.get("benchmark_no_repack", False) is benchmark
            and not row.get("diagnostic_no_repack")
            and (not benchmark or (row.get("model") == "Qwen3-1.7B"
                 and row.get("sha256") == MODELS["1.7B"][1] and row.get("context") == 2048))
            and row.get("question") == question and "stop" not in row
            and isinstance(row.get("answer"), str)
            and row["answer"].removesuffix("[end of text]").strip()}


def main(argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--model", choices=MODELS, required=True)
    indices = range(1, len(QUESTIONS) + 1)
    parser.add_argument("--question", type=int, choices=indices,
                        help="Run one public question (1-based, default all)")
    parser.add_argument("--diagnostic-512", action="store_true",
                        help="Use context 512 for diagnostics only, excluded from coverage")
    parser.add_argument("--diagnostic-no-repack", action="store_true",
                        help="Disable completion weight repacking for the 1.7B question 1 diagnostic")
    parser.add_argument("--benchmark-no-repack", action="store_true")
    args = parser.parse_args(argv)
    if args.benchmark_no_repack and (
            args.model != "1.7B" or args.question is None or args.diagnostic_512
            or args.diagnostic_no_repack):
        parser.error("benchmark requires one 1.7B question without diagnostics")
    if args.diagnostic_no_repack and not (
            args.diagnostic_512 and args.model == "1.7B" and args.question == 1):
        parser.error("--diagnostic-no-repack requires --diagnostic-512 --model 1.7B --question 1")
    diagnostic = {"diagnostic_no_repack": True} if args.diagnostic_no_repack else {}
    if args.benchmark_no_repack:
        diagnostic = {"benchmark_no_repack": True}
    context = DIAGNOSTIC_CONTEXT if args.diagnostic_512 else CONTEXT
    name = args.model
    if args.question is not None:
        indices = (args.question,)
    filename, digest = MODELS[name]
    model = ROOT / filename
    print(json.dumps(dict(model="Qwen3-" + name, sha256=digest, context=context, **diagnostic)), flush=True)
    with (ROOT / "pilot.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        baseline()
        for path, expected in (HASHES | {model: digest}).items():
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError("digest mismatch")
        base = baseline()
        print(json.dumps(base), flush=True)
        try:
            for index in indices:
                question = QUESTIONS[index - 1]
                row = dict(model="Qwen3-" + name, sha256=digest, context=context, index=index, question=question, tokenizer={}, generation={},
                           **diagnostic)
                try:
                    start = time.monotonic_ns()
                    prompt = frame(question)
                    row["frame_us"] = (time.monotonic_ns() - start) // 1000
                    raw = run(model, "llama-tokenize", prompt, ["--ids"],
                              base, row["tokenizer"], context)
                    row["tokens"] = count(raw, context)
                    row["answer"] = run(model, "llama-completion", prompt, [
                        "-n", "96", "-b", "64", "-ub", "64",
                        "--seed", "42", "--temp", "0", "--no-warmup", "--no-kv-offload",
                        "--no-op-offload", "--no-context-shift", "--no-conversation",
                        "--no-display-prompt", "--simple-io", "--perf",
                        *(["--no-repack"] if args.diagnostic_no_repack or args.benchmark_no_repack else []),
                    ], base, row["generation"], context)
                except (RuntimeError, ValueError, OSError) as exc:
                    row["stop"] = str(exc)
                    raise
                finally:
                    print(json.dumps(row, ensure_ascii=False), flush=True)
        finally:
            time.sleep(2)
            usage = resource.getrusage(resource.RUSAGE_CHILDREN)
            print(json.dumps(dict(after=sample(), max_child=usage.ru_maxrss / 1048576,
                                  cpu_s=usage.ru_utime + usage.ru_stime)))


if __name__ == "__main__":
    main()
