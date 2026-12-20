from datetime import datetime, timedelta, timezone

import pytest

from app.pulse import History, Observation, parse_memory

NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)
META = Observation(id="demo", source="fixture", source_ref="demo", observed_at=NOW)
RAW = b"MemTotal: 4096 kB\nMemAvailable: 2047 kB\n"


@pytest.mark.parametrize("raw", [b"", RAW * 2, RAW.replace(b"kB", b"MB"),
                                 RAW.replace(b"2047", b"4097"), b"x" * 65537])
def test_bad(raw):
    with pytest.raises(ValueError):
        parse_memory(META, raw)


def test_retention():
    history = History()
    for i in range(100):
        now = NOW + timedelta(minutes=i)
        sample = parse_memory(META.model_copy(update={"observed_at": now}), RAW)
        assert (sample.total_mib, sample.available_mib) == (4, 1)
        history.append(sample, now)
        history.append(sample, now)
    assert len(history.recent(now)) == 96
    with pytest.raises(ValueError):
        history.append(sample.model_copy(update={"id": "other"}), now)
    assert history.recent(now + timedelta(days=1)) == ()
    with pytest.raises(ValueError):
        history.recent(now)
