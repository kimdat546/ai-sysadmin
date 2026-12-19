"""Deterministic CPU protocol rehearsal. No runtime, host probes or scoring."""

import json
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass


def _integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("invalid simulated counter")
    return value


@dataclass(frozen=True)
class Limits:
    rss_mib: int = 2048
    timeout_ms: int = 5000
    threads: int = 2

    def __post_init__(self):
        for value in asdict(self).values():
            _integer(value, 1)


@dataclass(frozen=True)
class Event:
    delay_ms: int
    kind: str
    rss_mib: int | None = None
    threads: int | None = None
    alarm: str | None = None

    def __post_init__(self):
        _integer(self.delay_ms)
        if self.kind not in ("sample", "loaded", "token", "done", "error", "timeout"):
            raise ValueError("unknown event")
        if self.rss_mib is not None:
            _integer(self.rss_mib)
        if self.threads is not None:
            _integer(self.threads)
        if self.alarm not in (None, "swap_increase", "memory_pressure", "service_impact"):
            raise ValueError("unknown alarm")


@dataclass
class Clock:
    now_ms: int = 0

    def advance(self, delay_ms):
        self.now_ms += delay_ms


@dataclass
class Record:
    phase: str
    repeat: int
    case: str | None
    status: str = "missing"
    reason: str | None = None
    elapsed_ms: int | None = None
    load_ms: int | None = None
    ttft_ms: int | None = None
    completion_ms: int | None = None
    tokens: int | None = None
    tokens_per_second: float | None = None
    peak_rss_mib: int | None = None
    rss_samples: int = 0
    stop_sample: dict | None = None


def measure(row: Record, events: Iterable[Event], clock: Clock, limits: Limits):
    start = clock.now_ms
    needs_load = row.phase in ("cold", "preload")
    for event in events:
        # Samples after completion cover teardown outside the request deadline.
        remaining = (event.delay_ms if row.completion_ms is not None
                     else limits.timeout_ms - (clock.now_ms - start))
        clock.advance(min(event.delay_ms, remaining))
        row.elapsed_ms = clock.now_ms - start
        if event.delay_ms > remaining:
            row.status = "timeout"
            return  # Late samples were never observed.
        if event.rss_mib is not None:
            row.rss_samples += 1
            if row.peak_rss_mib is None or event.rss_mib > row.peak_rss_mib:
                row.peak_rss_mib = event.rss_mib
        if event.rss_mib is not None and event.rss_mib >= limits.rss_mib:
            row.reason = "rss_limit"
        elif event.threads is not None and event.threads > limits.threads:
            row.reason = "thread_limit"
        elif event.alarm:
            row.reason = event.alarm
        if row.reason:
            row.status = "stopped"
            row.stop_sample = asdict(event)
            return

        if event.kind == "sample":
            continue
        if row.completion_ms is not None:
            row.status, row.reason = "error", "event_after_done"
            return
        if event.kind in ("error", "timeout"):
            row.status = event.kind
            return
        if event.kind == "loaded" and needs_load:
            row.load_ms = row.elapsed_ms
            needs_load = False
            if row.phase == "preload":
                row.status = "ok"
                return
        elif event.kind == "token" and not needs_load:
            if row.ttft_ms is None:
                row.ttft_ms = row.elapsed_ms
                row.tokens = 1
            else:
                row.tokens += 1
        elif event.kind == "done" and row.ttft_ms is not None:
            row.status = "ok"
            row.completion_ms = row.elapsed_ms
            span = row.completion_ms - row.ttft_ms
            if span and row.tokens > 1:
                row.tokens_per_second = (row.tokens - 1) * 1000 / span
        else:
            row.status, row.reason = "error", "event_order"
            return
    if row.status == "missing":
        row.reason = "incomplete_stream"


def percentiles(values):
    ordered = sorted(x for x in values if x is not None)
    n = len(ordered)
    result = {"n": n}
    for p in (50, 95):
        result[f"p{p}"] = ordered[(p * n - 1) // 100] if n else None
    return result


def summarize(rows):
    counts = Counter(r.status for r in rows)
    success = [r for r in rows if r.status == "ok"]
    return {
        "planned": len(rows),
        "counts": {s: counts[s] for s in ("ok", "missing", "error", "timeout", "stopped")},
        "peak_rss_mib": max((r.peak_rss_mib for r in rows if r.rss_samples), default=None),
        "rss_samples": sum(r.rss_samples for r in rows),
        **{key: percentiles(getattr(r, key) for r in success)
           for key in ("load_ms", "ttft_ms", "completion_ms", "tokens_per_second")},
    }


Script = Callable[[str, int, str | None], Iterable[Event]]


def simulate(prompts: dict[str, str], script: Script, *, repeats=3,
             limits=Limits(), clock=None):
    """Script receives only phase, repeat and a single public prompt."""
    _integer(repeats, 1)
    if not prompts or any(type(x) is not str or not x.strip()
                          for pair in prompts.items() for x in pair):
        raise ValueError("expected public ID to prompt strings")
    clock = Clock() if clock is None else clock
    rows = []
    for phase in ("cold", "warm"):
        if phase == "warm":
            rows.extend([Record("preload", 0, None), Record("warmup", 0, None)])
        rows.extend(Record(phase, i, case)
                    for i in range(1, repeats + 1) for case in prompts)

    blocked = None
    for row in rows:
        if blocked:
            row.reason = blocked
            continue
        prompt = "Chào bạn" if row.phase == "warmup" else prompts.get(row.case)
        measure(row, script(row.phase, row.repeat, prompt), clock, limits)
        if row.status == "stopped":
            blocked = "budget_stop"
        elif row.phase in ("preload", "warmup") and row.status != "ok":
            blocked = "setup_failed"

    return {
        "source": "synthetic_self_test",
        "limits": asdict(limits),
        "stop_reason": next((r.reason for r in rows if r.status == "stopped"), None),
        "peak_rss_mib": max((r.peak_rss_mib for r in rows if r.rss_samples), default=None),
        "modes": {phase: summarize([r for r in rows if r.phase == phase])
                  for phase in ("cold", "warm")},
        "records": [asdict(r) for r in rows],
    }


def demo(phase, repeat, prompt):
    if phase in ("cold", "preload"):
        yield Event(100, "loaded", 300, 2)
        if phase == "preload":
            return
    if phase == "cold" and repeat == 2:
        yield Event(20, "error")
        return
    if phase == "cold" and repeat == 3:
        yield Event(5001, "token")
        return
    yield Event(20, "token", 2048 if phase == "warm" and repeat == 2 else 350)
    yield Event(10, "token")
    yield Event(10, "done")


if __name__ == "__main__":
    print(json.dumps(simulate({"demo": "Máy giả có trạng thái gì?"}, demo), indent=2))
