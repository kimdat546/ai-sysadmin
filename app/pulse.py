"""Parse supplied Linux snapshots only. No host, process or network discovery."""
import re
from collections import deque
from datetime import timedelta

from pydantic import TypeAdapter

from app.contracts import Observation
from app.registry import Count, UtcTimestamp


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
        self._rows = deque(maxlen=96)
        self._last = None

    def recent(self, now):
        now = TypeAdapter(UtcTimestamp).validate_python(now)
        if self._last and now < self._last:
            raise ValueError("clock moved backwards")
        self._last = now
        while self._rows and now - self._rows[0].observed_at >= timedelta(days=1):
            self._rows.popleft()
        return tuple(self._rows)

    def append(self, row: Pulse, now):
        rows = self.recent(now)
        if not timedelta() <= self._last - row.observed_at < timedelta(days=1):
            raise ValueError("outside retention")
        if rows:
            previous = rows[-1]
            if row == previous:
                return
            if (row.observed_at <= previous.observed_at or
                    (row.id, row.source, row.source_ref) !=
                    (previous.id, previous.source, previous.source_ref)):
                raise ValueError("mixed or unordered series")
        self._rows.append(row)
