"""Parse supplied Linux snapshots only. No host, process or network discovery."""
import re
from collections import deque
from datetime import timedelta

from pydantic import TypeAdapter

from app.contracts import Observation, Strict
from app.registry import Count, UtcTimestamp


UTC = TypeAdapter(UtcTimestamp)
RETENTION = timedelta(days=1)
MAX_SAMPLES = 96


class MemoryInput(Strict):
    meta: Observation
    meminfo: str


class Pulse(Observation):
    total_mib: Count
    available_mib: Count


def parse_memory(meta: Observation, raw: bytes):
    if type(raw) is not bytes or len(raw) > 65536:
        raise ValueError("invalid snapshot")
    values = {}
    for line in raw.splitlines():
        if line.startswith((b"MemTotal:", b"MemAvailable:")):
            match = re.fullmatch(rb"(MemTotal|MemAvailable):[ \t]+([0-9]{1,15}) kB", line)
            if not match or match[1] in values:
                raise ValueError("invalid memory field")
            values[match[1]] = int(match[2])
    if len(values) != 2 or not 1024 <= values[b"MemTotal"] or values[b"MemAvailable"] > values[b"MemTotal"]:
        raise ValueError("missing or inconsistent memory")
    return Pulse(**meta.model_dump(), total_mib=values[b"MemTotal"] // 1024,
                 available_mib=values[b"MemAvailable"] // 1024)


class History:
    """One series, at most 96 samples in memory. Expire on access."""
    def __init__(self):
        self._rows = deque(maxlen=MAX_SAMPLES)
        self._last = None
        self._identity = None

    def recent(self, now):
        now = UTC.validate_python(now)
        if self._last and now < self._last:
            raise ValueError("clock moved backwards")
        self._last = now
        while self._rows and now - self._rows[0].observed_at >= RETENTION:
            self._rows.popleft()
        return tuple(self._rows)

    def append(self, row: Pulse, now):
        now = UTC.validate_python(now)
        if not timedelta() <= now - row.observed_at < RETENTION:
            raise ValueError("outside retention")
        identity = row.id, row.source, row.source_ref
        if self._identity is not None and self._identity != identity:
            raise ValueError("mixed series")
        rows = self.recent(now)
        if rows and row.observed_at <= rows[-1].observed_at:
            if row in rows:
                return
            raise ValueError("conflicting or unordered sample")
        self._identity = identity
        self._rows.append(row)


def replay(inputs, hosts, source, now):
    """Sort a bounded batch before eviction so even superseded conflicts fail."""
    histories = {}
    for item in sorted(inputs, key=lambda item: item.meta.observed_at):
        meta = item.meta
        if meta.id not in hosts or meta.source != source or meta.observed_at > now:
            raise ValueError("invalid memory origin")
        row = parse_memory(meta, item.meminfo.encode("ascii"))
        if meta.id not in histories:
            histories[meta.id] = History()
        histories[meta.id].append(row, meta.observed_at)
    return {host: history.recent(now) for host, history in histories.items()}
