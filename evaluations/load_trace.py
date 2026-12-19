"""Bounded diagnostics for the public pilot's existing samples."""
from collections import deque
from time import monotonic_ns


class LoadTrace:
    def __init__(self, sample):
        self.sample = sample
        self.phase = "pre-hash"
        self.events = deque(maxlen=4096)
        self.dropped = 0
        self.start_ns = monotonic_ns()

    def __call__(self):
        current = self.sample()
        load = current["load"]
        if not self.events or self.events[-1][1:] != (self.phase, load):
            self.dropped += len(self.events) == self.events.maxlen
            self.events.append((monotonic_ns() - self.start_ns, self.phase, load))
        return current

    def report(self):
        return dict(start_ns=self.start_ns, dropped=self.dropped, events=list(self.events))
