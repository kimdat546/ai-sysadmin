import pytest

from evaluations.cpu import Clock, Event, Limits, demo, percentiles, simulate


def test_demo():
    report = simulate({"demo": "Giả lập"}, demo)
    assert report["source"] == "synthetic_self_test"
    cold, warm = report["modes"].values()
    assert cold["counts"] == dict(ok=1, timeout=1, missing=0, error=1, stopped=0)
    assert warm["counts"] == dict(ok=1, timeout=0, missing=1, error=0, stopped=1)
    assert cold["load_ms"] == dict(n=1, p50=100, p95=100)
    assert cold["ttft_ms"]["p50"] == 120
    assert cold["completion_ms"]["p95"] == 140
    assert warm["load_ms"] == dict(n=0, p50=None, p95=None)
    assert warm["ttft_ms"]["p50"] == 20
    assert warm["completion_ms"]["p95"] == 40
    assert warm["tokens_per_second"]["p50"] == 50
    assert report["peak_rss_mib"] == report["limits"]["rss_mib"] == 2048
    assert report["records"][3]["load_ms"] == 100
    assert report["records"][-1]["reason"] == "budget_stop"


def test_plan_clock_and_isolation():
    calls = []
    clock = Clock(99)

    def script(phase, i, prompt):
        calls.append((phase, i, prompt))
        if phase in ("preload", "cold"):
            yield Event(1, "loaded")
            if phase == "preload":
                return
        yield Event(100 if phase == "warmup" else 0, "token")
        yield Event(0, "done")

    report = simulate({"a": "Một", "b": "Hai"}, script, repeats=2, clock=clock)
    assert calls == [
        ("cold", 1, "Một"), ("cold", 1, "Hai"), ("cold", 2, "Một"), ("cold", 2, "Hai"),
        ("preload", 0, None), ("warmup", 0, "Chào bạn"),
        ("warm", 1, "Một"), ("warm", 1, "Hai"), ("warm", 2, "Một"), ("warm", 2, "Hai"),
    ]
    assert clock.now_ms == 204
    assert report["peak_rss_mib"] is None
    assert report["modes"]["warm"]["completion_ms"] == dict(n=4, p50=0, p95=0)
    assert report["modes"]["cold"]["tokens_per_second"]["n"] == 0


def test_nearest_rank():
    assert percentiles([None, *range(20, 0, -1)]) == dict(n=20, p50=10, p95=19)
    assert percentiles([3, 1, 2]) == dict(n=3, p50=2, p95=3)


@pytest.mark.parametrize("event,reason", [
    (Event(2, "sample", 9), "rss_limit"),
    (Event(2, "sample", threads=3), "thread_limit"),
    *((Event(2, "sample", alarm=a), a)
      for a in ("swap_increase", "memory_pressure", "service_impact")),
])
def test_stop_immediately(event, reason):
    def script(*args):
        yield event
        pytest.fail("consumed after stop")

    report = simulate({"a": "A"}, script, limits=Limits(rss_mib=8))
    assert report["stop_reason"] == reason
    assert report["records"][0]["stop_sample"]["delay_ms"] == 2
    assert all(r["status"] == "missing" for r in report["records"][1:])


def test_timeout_and_missing():
    def script(phase, i, prompt):
        if phase == "cold":
            yield Event(1, "loaded", 0)
            yield Event(1, "token")
            yield Event(i, "done", 99 if i > 1 else 2)

    report = simulate({"a": "A"}, script, limits=Limits(10, 3))
    first, late, _, preload, *rest = report["records"]
    assert first["completion_ms"] == 3
    assert late["elapsed_ms"] == 3 and late["ttft_ms"] == 2
    assert late["completion_ms"] is None and late["peak_rss_mib"] == 0
    assert report["peak_rss_mib"] == 2
    assert preload["status"] == "missing" and preload["elapsed_ms"] is None
    assert all(r["reason"] == "setup_failed" for r in rest)
    assert report["modes"]["warm"]["counts"]["missing"] == 3


@pytest.mark.parametrize("events,status", [
    ([], "missing"),
    ([Event(1, "loaded"), Event(1, "token")], "missing"),
    ([Event(0, "token")], "error"),
    ([Event(0, "loaded"), Event(0, "loaded")], "error"),
    ([Event(0, "loaded"), Event(0, "done")], "error"),
    ([Event(0, "timeout")], "timeout"),
])
def test_partial_or_bad_response(events, status):
    report = simulate({"x": "X"}, lambda *_: events, repeats=1)
    assert report["records"][0]["status"] == status
    assert report["modes"]["cold"]["ttft_ms"]["p95"] is None


@pytest.mark.parametrize("bad", [-1, True, 0.5, float("nan")])
def test_invalid_counter(bad):
    with pytest.raises(ValueError):
        Event(bad, "sample")
    with pytest.raises(ValueError):
        Limits(threads=bad)


def test_reject_label_bundle():
    with pytest.raises(ValueError):
        simulate({"x": {"prompt": "A", "label": "B"}}, demo)


def test_teardown_peak_after_completion():
    events = [Event(1, "loaded"), Event(1, "token"), Event(1, "done"),
              Event(100, "sample", 2049)]
    report = simulate({"a": "A"}, lambda *_: events, limits=Limits(timeout_ms=3))
    first = report["records"][0]
    assert first["completion_ms"] == 3
    assert first["elapsed_ms"] == 103
    assert first["status"] == "stopped"
    assert report["peak_rss_mib"] == 2049


def test_failed_warmup_skips_warm_requests():
    def script(phase, i, prompt):
        assert phase != "warm"
        if phase == "warmup":
            yield Event(20, "error", 900)
        else:
            yield from demo(phase, i, prompt)

    report = simulate({"a": "A"}, script, repeats=1)
    assert report["peak_rss_mib"] == 900
    assert report["modes"]["warm"]["peak_rss_mib"] is None
    assert report["records"][-1]["reason"] == "setup_failed"
