import json

import pytest

from evaluations import pilot as p


def test_fixture_order():
    frames = [p.frame(q) for q in p.QUESTIONS]
    data = [json.loads(f.split("user\n")[1].splitlines()[0]) for f in frames]
    assert [d["reason"] for d in data] == [
        None, None, None, "nguồn mâu thuẫn", "nguồn quá hạn", "không khớp"
    ]
    assert all(f.endswith("</think>\n\n") for f in frames)
    assert all(q in f for q, f in zip(p.QUESTIONS, frames, strict=True))


def test_reserve():
    assert p.count(json.dumps([0] * 1792)) == 1792


@pytest.mark.parametrize("ids", [[], [True], [-1], {}, [1] * 1793])
def test_refuse_bad_tokens(ids):
    with pytest.raises(ValueError):
        p.count(json.dumps(ids))


@pytest.mark.parametrize("change,rss,seconds,reason", [
    ({"pressure": 2}, 0, 0, "pressure"),
    ({"available": 2047}, 0, 0, "pressure"),
    ({"swap": 1.01}, 0, 0, "swap"),
    ({"load": 5}, 0, 0, "load"),
    ({}, 2000, 0, "rss"),
    ({}, 0, 30, "timeout"),
])
def test_stop(change, rss, seconds, reason):
    base = dict(pressure=1, available=5000, swap=1, load=3)
    p.guard(base, base, 100, 1)
    with pytest.raises(RuntimeError, match=reason):
        p.guard(base, base | change, rss, seconds)


@pytest.mark.parametrize("context,child_mib,reason", [(2048, 2, "pressure"), (512, 1999, "rss")])
def test_cleanup_on_guard(monkeypatch, context, child_mib, reason):
    from io import BytesIO
    from unittest.mock import Mock

    proc = Mock(stdout=BytesIO(), stderr=BytesIO(), pid=1)
    proc.poll.return_value = None
    base = dict(pressure=1, available=5000, swap=1, load=3)
    monkeypatch.setattr(p, "sample", Mock(side_effect=[base, base | {"pressure": 2 if reason == "pressure" else 1}]))
    monkeypatch.setattr(p, "task_info", Mock(side_effect=[
        p.TaskInfo(resident=1 << 20), p.TaskInfo(resident=child_mib << 20, threads=3)]))
    monkeypatch.setattr(p.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(p.os, "set_blocking", Mock())
    proc.stdout.fileno = proc.stderr.fileno = lambda: 1
    stats = {}
    with pytest.raises(RuntimeError, match=reason):
        p.run("test", "llama-tokenize", "hello", [], base, stats, context)
    cmd = p.subprocess.Popen.call_args.args[0]
    assert cmd[cmd.index("-c") + 1] == str(context)
    proc.kill.assert_called_once()
    proc.wait.assert_called_once()
    assert stats["peak"] == 1 + child_mib
    assert stats["child"][0]["parent_rss_bytes"] == 1 << 20
    assert stats["child"][0]["child_rss_bytes"] == child_mib << 20
    assert stats["child"][0]["threads"] == 3
    assert proc.stdout.closed and proc.stderr.closed


@pytest.mark.parametrize("options,size", [([], 1793), (["--diagnostic-512"], 257)])
def test_no_generation_on_overflow(monkeypatch, tmp_path, options, size):
    import hashlib
    import sys
    from unittest.mock import Mock

    (tmp_path / "tiny").write_bytes(b"x")
    monkeypatch.setattr(p, "ROOT", tmp_path)
    monkeypatch.setattr(p, "HASHES", {})
    monkeypatch.setattr(p, "MODELS", {"tiny": ("tiny", hashlib.sha256(b"x").hexdigest())})
    monkeypatch.setattr(sys, "argv", ["pilot", "--model", "tiny", *options])
    monkeypatch.setattr(p, "baseline", lambda: {})
    monkeypatch.setattr(p, "sample", lambda: {})
    monkeypatch.setattr(p.time, "sleep", lambda n: None)
    worker = Mock(return_value=json.dumps([1] * size))
    monkeypatch.setattr(p, "run", worker)
    with pytest.raises(ValueError, match="context overflow"):
        p.main()
    worker.assert_called_once()
    assert worker.call_args.args[1] == "llama-tokenize"


def test_busy_preflight(monkeypatch):
    monkeypatch.setattr(p.time, "sleep", lambda n: None)
    monkeypatch.setattr(p, "sample", lambda: dict(pressure=1, available=5000, swap=0, load=6))
    with pytest.raises(RuntimeError, match="busy baseline"):
        p.baseline()


class Clock:
    def __init__(self):
        self.now = 0
        self.late = 0
        self.after_return = 0
        self.requests = []

    def monotonic_ns(self):
        stamp = self.now
        if self.requests:
            self.now += self.after_return
            self.after_return = 0
        return stamp

    def sleep(self, seconds):
        requested = round(seconds * 1e9)
        self.requests.append(requested)
        if self.late is None:
            raise RuntimeError("wait failed")
        self.now += requested + self.late


def exercise(monkeypatch, *, startup=10, io=5, probes=35, overhead=0, late=0,
             after_return=0, exit_code=0, reason=None, race=False, drain=0, live=False, second_probe=None, trace_ns=0,
             grace_ms=None, parent_fault=False):
    """Phase costs in ms, wake lateness in ns. Worker exits after one cycle by default."""
    from unittest.mock import Mock

    clock = Clock()
    clock.late = late
    clock.after_return = after_return

    class Samples(list):
        def append(self, item):
            clock.now += trace_ns
            super().append(item)

    class Stats(dict):
        def update(self, **kwargs):
            super().update(**kwargs)
            if "child" in kwargs:
                self["child"] = Samples()

        def __setitem__(self, key, value):
            super().__setitem__(key, value)
            if key == "sample_ms":
                clock.now += round(overhead * 1_000_000)

    stats = Stats()
    base = dict(pressure=1, available=5000, swap=1, load=3)
    proc = Mock(pid=123, returncode=None)

    def spawn(*args, **kwargs):
        clock.now += startup * 1_000_000
        return proc

    def poll():
        assert proc.poll.call_count <= 5
        if not live and grace_ms is None and proc.poll.call_count > 1:
            proc.returncode = exit_code
        return proc.returncode

    def wait(timeout=None):
        if timeout is not None:
            assert grace_ms is not None and timeout == 0.05
            clock.now += int(min(grace_ms, 50) * 1_000_000)
            if grace_ms > 50:
                raise p.subprocess.TimeoutExpired("synthetic", timeout)
            proc.returncode = exit_code
        return proc.returncode

    def read():
        if proc.stdout.read.call_count == 1:
            if io is None:
                raise RuntimeError("read failed")
            clock.now += round(io * 1_000_000)
            return b"ok"
        clock.now += drain * 1_000_000
        return b"!"

    def task_info(pid):
        if pid == proc.pid:
            cost = second_probe if second_probe is not None and proc.poll.call_count == 2 else probes
            clock.now += round(cost * 1_000_000)
            if race:
                raise RuntimeError("missing task info")
            return p.TaskInfo(resident=1 << 20, total_user=50, total_system=20,
                              threads=4, running=2)
        assert pid == p.os.getpid()
        if parent_fault:
            raise RuntimeError("parent task info")
        return p.TaskInfo(resident=1 << 20, threads=99)

    proc.kill.side_effect = lambda: setattr(proc, "returncode", -9)
    proc.poll.side_effect = poll
    proc.wait.side_effect = wait
    proc.stdout.read.side_effect = read
    proc.stderr.read.return_value = b"worker error"
    monkeypatch.setattr(p, "time", clock)
    monkeypatch.setattr(p, "sample", base.copy)
    monkeypatch.setattr(p, "task_info", task_info)
    monkeypatch.setattr(p.subprocess, "Popen", spawn)
    monkeypatch.setattr(p.os, "set_blocking", Mock())
    args = ("dummy", "dummy", "", [], base, stats)
    if reason:
        with pytest.raises(RuntimeError, match=reason):
            p.run(*args)
    else:
        assert p.run(*args) == "ok!"
    assert [c.kwargs for c in proc.wait.call_args_list] == (
        [{"timeout": 0.05}, {}] if grace_ms is not None else [{}])
    if live:
        proc.kill.assert_called_once()
        assert stats["exit"] == -9
    else:
        proc.kill.assert_not_called()
        assert stats["exit"] == exit_code
    proc.stdout.close.assert_called_once()
    proc.stderr.close.assert_called_once()
    return stats, clock.requests


def test_mac_interval(monkeypatch):
    stats, requests = exercise(monkeypatch, io=0.046, probes=0.101459, overhead=0.001208,
                               late=129_564_917, live=True, reason="monitor lag")
    assert requests == [99_851_333]
    assert stats["gap_ms"] == 229.564917
    assert stats["wait_ms"] == 229.41625
    assert stats["wake_late_ms"] == 129.564917


@pytest.mark.parametrize("extra", [-1, 0, 1])
def test_delay_after_wait(monkeypatch, extra):
    failed = extra > 0
    stats, requests = exercise(monkeypatch, after_return=100_000_000 + extra,
                               live=failed, reason="monitor lag" if failed else None)
    assert requests == [60_000_000]
    assert stats["wait_ms"] == 60
    assert stats["after_wait_ms"] == stats["wake_late_ms"] == (100_000_000 + extra) / 1e6
    assert stats["gap_ms"] == (200_000_000 + extra) / 1e6


def test_wait_error(monkeypatch):
    exercise(monkeypatch, late=None, live=True, reason="wait failed")


def test_read_error(monkeypatch):
    exercise(monkeypatch, io=None, live=True, reason="read failed")


def test_io_at_limit_still_probes(monkeypatch):
    stats, requests = exercise(monkeypatch, io=200, probes=0)
    assert not requests and stats["peak"] == 2
    assert stats["gap_ms"] == 200
    assert stats["wait_ms"] is stats["after_wait_ms"] is None


def test_io_overrun_stops_before_probe(monkeypatch):
    stats, requests = exercise(monkeypatch, io=200.000001, live=True, reason="monitor lag")
    assert not requests and stats["peak"] == 0
    assert stats["sample_ms"] == 200.000001
    assert stats["probe_ms"] is None


def test_skip_zero_sleep(monkeypatch):
    stats, requests = exercise(monkeypatch, probes=145, late=60_000_000)
    assert stats["gap_ms"] == 150
    assert requests == []


def test_recompute_budget_after_bookkeeping(monkeypatch):
    stats, requests = exercise(monkeypatch, overhead=110)
    assert stats["gap_ms"] == 150
    assert requests == []


def test_phase_budget(monkeypatch):
    stats, requests = exercise(monkeypatch, overhead=8, late=4_000_000)
    assert requests == [52_000_000]
    assert stats["startup_ms"] == 10
    assert stats["first_ms"] == 15
    assert stats["io_ms"] == 5
    assert stats["probe_ms"] == 35
    assert stats["sample_ms"] == 40
    assert stats["before_sleep_ms"] == 8
    assert stats["sleep_ms"] == 52
    assert stats["wake_late_ms"] == 4
    assert stats["gap_ms"] == 104
    assert stats["ms"] == 114


@pytest.mark.parametrize("options", [
    dict(startup=200), dict(probes=195), dict(late=100_000_000), dict(drain=200),
])
def test_exact_limit(monkeypatch, options):
    stats, _ = exercise(monkeypatch, **options)
    assert "lag_phase" not in stats


@pytest.mark.parametrize("options,phase,key", [
    (dict(startup=230), "startup", "startup_ms"),
    (dict(probes=225), "sample", "probe_ms"),
    (dict(io=201), "sample", "io_ms"),
    (dict(overhead=161), "interval", "gap_ms"),
    (dict(late=100_000_001), "interval", "gap_ms"),
    (dict(drain=201), "drain", "drain_ms"),
])
def test_monitor_lag(monkeypatch, options, phase, key):
    stats, _ = exercise(monkeypatch, **options, reason="monitor lag", live=phase != "drain")
    assert stats["lag_phase"] == phase
    assert stats[key] > 200
    if "late" in options:
        assert stats["gap_ms"] == 200.000001
        assert stats["wake_late_ms"] == 100.000001
    if "overhead" in options:
        assert stats["wake_late_ms"] is None


def test_exit_during_probe(monkeypatch):
    stats, requests = exercise(monkeypatch, race=True)
    assert requests == []
    assert stats["gap_ms"] == 40
    assert stats["wake_late_ms"] is None


@pytest.mark.parametrize("delay,code,reason", [
    (20, 0, None), (50, 0, None), (12, 3, "worker error"), (51, 0, "missing task info"),
])
def test_child_exit_grace(monkeypatch, delay, code, reason):
    stats, requests = exercise(monkeypatch, race=True, grace_ms=delay, exit_code=code,
                               reason=reason, live=delay > 50)
    assert requests == []
    assert stats["ms"] == 50 + min(delay, 50)


def test_child_exit_grace_charged_to_lag(monkeypatch):
    stats, _ = exercise(monkeypatch, probes=170, race=True, grace_ms=30, reason="monitor lag")
    assert stats["lag_phase"] == "sample" and stats["sample_ms"] == 205


def test_child_exit_grace_reaches_final_guard(monkeypatch):
    # A guard refusing the elapsed time incl. the wait must still block the output.
    original = p.guard
    measured = []

    def check(base, current, rss, elapsed):
        original(base, current, rss, elapsed)
        measured.append(elapsed)
        if elapsed >= 0.1:
            raise RuntimeError("synthetic elapsed limit")

    monkeypatch.setattr(p, "guard", check)
    exercise(monkeypatch, grace_ms=50, race=True, reason="synthetic elapsed limit")
    assert measured[-1] == 0.1


def test_parent_task_info_always_fatal(monkeypatch):
    exercise(monkeypatch, parent_fault=True, reason="parent task info")


def test_worker_failed(monkeypatch):
    exercise(monkeypatch, exit_code=3, reason="worker error")


def test_second_sample_lag_has_no_stale_sleep(monkeypatch):
    stats, requests = exercise(monkeypatch, live=True, second_probe=205, reason="monitor lag")
    assert requests == [60_000_000]
    assert stats["lag_phase"] == "sample"
    assert stats["sample_ms"] == 205
    assert "wait_ms" not in stats and "after_wait_ms" not in stats
    assert "sleep_ms" not in stats and "gap_ms" not in stats


@pytest.mark.parametrize("value", ["0", "-1", "7", "2.5", "text"])
def test_invalid_index_before_lock(monkeypatch, tmp_path, value):
    monkeypatch.setattr(p, "ROOT", tmp_path)
    with pytest.raises(SystemExit) as exc:
        p.main(["--model", "0.6B", "--question", value])
    assert exc.value.code == 2
    assert not (tmp_path / "pilot.lock").exists()


@pytest.mark.parametrize("index", [None, 1, 6, 4])
@pytest.mark.parametrize("diagnostic", [False, True])
def test_public_selection(monkeypatch, tmp_path, capsys, index, diagnostic):
    import hashlib
    from unittest.mock import Mock

    (tmp_path / "tiny").write_bytes(b"x")
    monkeypatch.setattr(p, "ROOT", tmp_path)
    monkeypatch.setattr(p, "HASHES", {})
    monkeypatch.setattr(p, "MODELS", {"tiny": ("tiny", hashlib.sha256(b"x").hexdigest())})
    baseline = Mock(return_value={})
    monkeypatch.setattr(p, "baseline", baseline)
    monkeypatch.setattr(p, "sample", lambda: {})
    monkeypatch.setattr(p.time, "sleep", lambda n: None)
    selected = [index] if index else list(range(1, 7))
    worker = Mock(side_effect=["[1]", RuntimeError("load")] if index == 4
                  else [json.dumps([0] * 256), "answer"] * len(selected))
    monkeypatch.setattr(p, "run", worker)
    argv = ["--model", "tiny"] + (["--question", str(index)] if index else [])
    context = 512 if diagnostic else 2048
    if diagnostic:
        argv.append("--diagnostic-512")
    if index == 4:
        with pytest.raises(RuntimeError, match="load"):
            p.main(argv)
    else:
        p.main(argv)
    assert baseline.call_count == 2
    for call in worker.call_args_list:
        assert call.args[6] == context
        if call.args[1] == "llama-completion":
            assert call.args[3][:6] == ["-n", "96", "-b", "64", "-ub", "64"]
            assert "--no-context-shift" in call.args[3]
    assert [call.args[2] for call in worker.call_args_list] == [
        p.frame(p.QUESTIONS[i - 1]) for i in selected for _ in range(2)]
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert rows[0]["context"] == context
    assert all(r["context"] == context for r in rows if "question" in r)
    assert [r["index"] for r in rows if "question" in r] == selected
    if index == 4:
        assert rows[-2]["stop"] == "load" and "after" in rows[-1]
    assert p.answered_indices(rows) == (set() if diagnostic or index == 4 else set(selected))


def test_distinct_outputs_across_logs():
    first = dict(question=p.QUESTIONS[0], answer="bad format")
    assert p.answered_indices([
        first, first, dict(question=p.QUESTIONS[1], tokens=211),
        dict(question=p.QUESTIONS[2], answer="partial", stop="load"),
        dict(question=p.QUESTIONS[3], answer=" [end of text]"),
        dict(question=p.QUESTIONS[4], answer=" "),
        dict(question=p.QUESTIONS[5], answer="Thiếu căn cứ"),
        dict(question="unknown", answer="x"),
    ]) == {1, 6}


def test_load_trace_before_guard(monkeypatch):
    from evaluations import load_trace

    ticks = iter([100, 110, 120, 130])
    monkeypatch.setattr(load_trace, "monotonic_ns", lambda: next(ticks))
    base = dict(pressure=1, available=5000, swap=1, load=3)
    samples = iter([base, base, base, base | dict(load=5)])
    trace = load_trace.LoadTrace(samples.__next__)
    for _ in range(2):
        assert trace() is base
    trace.phase = "1/llama-tokenize"
    p.guard(base, trace(), 0, 0)
    with pytest.raises(RuntimeError, match="load"):
        p.guard(base, trace(), 0, 0)
    assert trace.report() == dict(start_ns=100, dropped=0, events=[
        (10, "pre-hash", 3), (20, trace.phase, 3), (30, trace.phase, 5)])


def test_load_trace_bounded():
    from evaluations.load_trace import LoadTrace

    trace = LoadTrace(lambda: {"load": next(values)})
    values = iter(range(4100))
    for _ in range(4100):
        trace()
    assert trace.dropped == 4
    assert len(trace.events) == 4096
    assert trace.events[0][-1] == 4
    assert trace.events[-1][-1] == 4099


def test_child_sample(monkeypatch):
    assert p.ctypes.sizeof(p.TaskInfo) == 96
    monkeypatch.setattr(p, "NUMER", 125)
    monkeypatch.setattr(p, "DENOM", 3)
    stats, requests = exercise(monkeypatch)
    assert stats["child"] == [dict(monotonic_ns=50_000_000, load=3,
                                  parent_rss_bytes=1 << 20, child_rss_bytes=1 << 20,
                                  cpu_ns=2916, threads=4, running=2)]
    assert requests == [60_000_000]


def test_child_cost_counts_toward_lag(monkeypatch):
    stats, requests = exercise(monkeypatch, trace_ns=160_000_001,
                               live=True, reason="monitor lag")
    assert stats["lag_phase"] == "sample"
    assert stats["probe_ms"] == 195.000001
    assert len(stats["child"]) == 1
    assert requests == []


@pytest.mark.parametrize("args", [
    ["--model", "1.7B", "--question", "1"],
    ["--model", "1.7B", "--diagnostic-512"],
    ["--model", "1.7B", "--diagnostic-512", "--question", "2"],
    ["--model", "0.6B", "--diagnostic-512", "--question", "1"],
])
def test_no_repack_scope(monkeypatch, tmp_path, args):
    monkeypatch.setattr(p, "ROOT", tmp_path)
    with pytest.raises(SystemExit) as exc:
        p.main([*args, "--diagnostic-no-repack"])
    assert exc.value.code == 2
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("enabled,error", [
    (False, None), (True, None), (True, "rss"), (True, "unknown option"),
])
@pytest.mark.parametrize("benchmark", [False, True])
def test_repack_completion(monkeypatch, tmp_path, capsys, enabled, error, benchmark):
    import hashlib
    from unittest.mock import Mock

    (tmp_path / "fixture").write_bytes(b"x")
    monkeypatch.setattr(p, "ROOT", tmp_path)
    monkeypatch.setattr(p, "HASHES", {})
    monkeypatch.setattr(p, "MODELS", {"1.7B": ("fixture", hashlib.sha256(b"x").hexdigest())})
    base = dict(pressure=1, available=5000, swap=1, load=3)
    monkeypatch.setattr(p, "baseline", base.copy)
    monkeypatch.setattr(p, "sample", base.copy)
    monkeypatch.setattr(p.time, "sleep", lambda n: None)
    monkeypatch.setattr(p.os, "set_blocking", Mock())
    monkeypatch.setattr(p, "task_info", Mock(side_effect=[
        p.TaskInfo(resident=36 << 20), p.TaskInfo(resident=1964 << 20)]))

    def fake(code, output, stderr):
        proc = Mock(pid=123, returncode=code)
        proc.poll.return_value = code
        proc.stdout.read.return_value = output
        proc.stderr.read.return_value = stderr
        proc.kill.side_effect = lambda: setattr(proc, "returncode", -9)
        return proc

    tokenizer = fake(0, b"[1]", b"")
    completion = fake(None if error == "rss" else int(bool(error)), b"ok", (error or "").encode())
    spawn = Mock(side_effect=[tokenizer, completion])
    monkeypatch.setattr(p.subprocess, "Popen", spawn)
    args = ["--model", "1.7B", "--question", "1", "--diagnostic-512"]
    if benchmark:
        args.pop()
        args[-1] = "6"
    if enabled:
        args.append("--benchmark-no-repack" if benchmark else "--diagnostic-no-repack")
    if error:
        with pytest.raises(RuntimeError, match=error):
            p.main(args)
    else:
        p.main(args)
    first, second = [call.args[0] for call in spawn.call_args_list]
    assert "--no-repack" not in first
    assert second.count("--no-repack") == int(enabled)
    assert second[:4] == ["/usr/bin/sandbox-exec", "-p", p.PROFILE, str(p.BIN / "llama-completion")]
    assert second[4:17] == ["--offline", "-m", str(tmp_path / "fixture"), "-t", "1", "-tb", "1",
                            "-c", "2048" if benchmark else "512", "-ngl", "0", "--device", "none"]
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    row = rows[-2]
    for entry in (rows[0], row):
        assert entry.get("benchmark_no_repack" if benchmark else "diagnostic_no_repack", False) is enabled
    assert row.get("stop") == error
    assert ("answer" in row) == (error is None)
    # The public pilot's default still repacks; its contract is not the blind runner's.
    public_flags = [
        "-n", "96", "-b", "64", "-ub", "64", "--seed", "42", "--temp", "0",
        "--no-warmup", "--no-kv-offload", "--no-op-offload", "--no-context-shift",
        "--no-conversation", "--no-display-prompt", "--simple-io", "--perf",
    ]
    source = ["--no-escape", "-p", p.frame(p.QUESTIONS[5 if benchmark else 0])]
    assert first == second[:3] + [str(p.BIN / "llama-tokenize")] + second[4:17] + source + ["--ids"]
    assert second[17:] == source + public_flags + (["--no-repack"] if enabled else [])
    assert p.answered_indices(rows) == ({6} if benchmark and not enabled else set())
    assert p.answered_indices(rows, benchmark=True) == ({6} if benchmark and enabled and not error else set())
    if error == "rss":
        completion.kill.assert_called_once()
        assert row["generation"]["peak"] == 2000
    for proc in (tokenizer, completion):
        proc.wait.assert_called_once()
        proc.stdout.close.assert_called_once()
        proc.stderr.close.assert_called_once()


def test_rss_gap_even_when_ticks_on_time(monkeypatch):
    stats, _ = exercise(monkeypatch, live=True, second_probe=145, reason="monitor lag")
    assert stats["lag_phase"] == "rss"
    assert stats["rss_gap_ms"] == 205


def test_mac13_interval(monkeypatch):
    stats, requests = exercise(monkeypatch, io=0.038125, probes=0.081292,
                               overhead=0.002167, late=106_461_584,
                               after_return=2125, live=True, reason="monitor lag")
    assert requests == [99_878_416]
    assert stats["sample_ms"] == 0.119417
    assert stats["wait_ms"] == 206.34
    assert stats["after_wait_ms"] == 0.002125
    assert stats["gap_ms"] == 206.463709
    assert stats["lag_phase"] == "interval"


@pytest.mark.parametrize("args", ["0.6B --question 1", "1.7B", "1.7B --question 1 --diagnostic-512",
                                  "1.7B --question 1 --diagnostic-no-repack"])
def test_benchmark_scope(args):
    with pytest.raises(SystemExit):
        p.main(["--benchmark-no-repack", "--model", *args.split()])


def test_benchmark_identity():
    row = dict(model="Qwen3-1.7B", context=2048, sha256=p.MODELS["1.7B"][1],
               question=p.QUESTIONS[0], answer="x", benchmark_no_repack=True)
    rows = [row | change for change in (dict(context=512), dict(sha256="bad"),
            dict(model="Qwen3-0.6B"), dict(benchmark_no_repack=False))]
    with pytest.raises(ValueError):
        p.answered_indices(rows)
    assert not p.answered_indices(rows, benchmark=True, model=row["model"])


@pytest.mark.parametrize("bad", range(3))
def test_benchmark_hash_before_worker(monkeypatch, tmp_path, bad):
    from unittest.mock import Mock
    paths = [tmp_path / name for name in ("tokenizer", "completion", "model.gguf")]
    for i, path in enumerate(paths):
        path.write_bytes(b"bad" if i == bad else b"x")
    digest = p.hashlib.sha256(b"x").hexdigest()
    monkeypatch.setattr(p, "ROOT", tmp_path)
    monkeypatch.setattr(p, "HASHES", dict.fromkeys(paths[:2], digest))
    monkeypatch.setattr(p, "MODELS", {"1.7B": ("model.gguf", digest)})
    monkeypatch.setattr(p, "baseline", Mock())
    monkeypatch.setattr(p, "run", Mock())
    with pytest.raises(ValueError, match="digest"):
        p.main(["--model", "1.7B", "--question", "1", "--benchmark-no-repack"])
    p.run.assert_not_called()
    p.baseline.assert_called_once()
