"""Additional Mac pilot limits. Use a fresh instance per diagnostic."""
import fcntl
import math
import time

from evaluations import pilot

_guard = pilot.guard


def _memory(current, swap):
    if any(not math.isfinite(current[k]) or current[k] < 0
           for k in ("load", "swap", "available")):
        raise RuntimeError("invalid sample")
    if current["pressure"] != 1 or current["available"] < 4096:
        raise RuntimeError("headroom")
    if current["swap"] > swap:
        raise RuntimeError("swap")


def recover(previous_floor, swap, record):
    """Return only the swap ceiling after 11 consecutive live recovery samples."""
    if not all(math.isfinite(x) and x >= 0 for x in (previous_floor, swap)):
        raise ValueError("invalid previous limits")
    deadline = time.monotonic() + 120
    count = 0
    while time.monotonic() < deadline:
        with (pilot.ROOT / "pilot.lock").open("r") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            current = pilot.sample()
            now = time.monotonic()
            record(now, current)
            _memory(current, swap)
            swap = current["swap"]
            load = current["load"]
            if not count:
                low, first = load, now
            low = min(low, load)
            if load >= min(6, previous_floor + 2, low + 2):
                count = 0
            else:
                count += 1
                if count >= 11 and now - first >= 10 and now < deadline:
                    return swap
        time.sleep(1)
    raise RuntimeError("recovery deadline")


class RunGuard:
    def __init__(self, swap):
        self.swap = swap
        self.floor = None

    def __call__(self, base, current, rss, elapsed):
        # pilot.baseline calls this first under main's exclusive lock.
        _guard(base, current, rss, elapsed)
        _memory(current, self.swap)
        load = current["load"]
        if load >= 6:
            raise RuntimeError("load")
        if self.floor is not None:
            _guard(dict(load=self.floor, swap=self.swap), current, rss, elapsed)
        self.floor = load if self.floor is None else min(self.floor, load)
        self.swap = current["swap"]
