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


def test_rejected_clock_and_series_cannot_replace_history():
    h = History()
    first = parse_memory(META, RAW)
    tick = timedelta(microseconds=1)
    second = first.model_copy(update={"observed_at": NOW + tick})
    h.append(first, NOW)
    with pytest.raises(ValueError):
        h.append(second, NOW)
    h.append(second, NOW + tick)
    h.append(first, NOW + tick)
    with pytest.raises(ValueError):
        h.append(first.model_copy(update={"available_mib": 0}), NOW + tick)
    with pytest.raises(ValueError):
        h.recent(NOW)
    assert h.recent(NOW + timedelta(days=1) - tick) == (first, second)
    assert h.recent(NOW + timedelta(days=1)) == (second,)
    with pytest.raises(ValueError):
        h.append(first, NOW + timedelta(days=1))
    later = NOW + timedelta(days=2)
    assert not h.recent(later)
    with pytest.raises(ValueError):
        h.append(first.model_copy(update={"source_ref": "other", "observed_at": later}), later)
