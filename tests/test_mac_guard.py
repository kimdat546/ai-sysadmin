import fcntl
from types import SimpleNamespace

import pytest

from evaluations import mac_guard as m

BASE = dict(load=3, swap=2, pressure=1, available=4096)


@pytest.fixture
def clock(monkeypatch, tmp_path):
    ticks = []
    (tmp_path / "pilot.lock").touch()
    monkeypatch.setattr(m.pilot, "ROOT", tmp_path)
    monkeypatch.setattr(m, "time", SimpleNamespace(monotonic=lambda: sum(ticks), sleep=ticks.append))
    monkeypatch.setattr(m.pilot, "sample", lambda: BASE.copy())
    return ticks


def test_separate_windows(clock, monkeypatch):
    rows = []
    # Exactly +2 invalidates the partial recovery streak.
    loads = iter([1] * 10 + [3] + [1] * 11)
    monkeypatch.setattr(m.pilot, "sample", lambda: dict(BASE, load=next(loads)))
    guard = m.RunGuard(m.recover(1, 2, lambda t, s: rows.append(t)))
    assert len(rows) == 22 and rows[-1] - rows[-11] == 10
    assert guard.floor is None
    for load in (3, 2, 3, 3.99):
        guard(BASE, dict(BASE, load=load), 0, 0)
    assert guard.floor == 2
    with pytest.raises(RuntimeError, match="load"):
        guard(BASE, dict(BASE, load=4), 0, 0)


def test_lock(clock):
    with (m.pilot.ROOT / "pilot.lock").open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            m.recover(3, 2, lambda *_: pytest.fail())
    assert not clock


def test_previous_limit(clock):
    with pytest.raises(RuntimeError, match="deadline"):
        m.recover(1, 2, lambda *_: None)
    assert sum(clock) == 120


def test_swap(clock):
    with pytest.raises(RuntimeError, match="swap"):
        m.recover(3, 1, lambda *_: None)
    guard = m.RunGuard(m.recover(3, 2, lambda *_: None))
    guard(BASE, dict(BASE, swap=1), 0, 0)
    with pytest.raises(RuntimeError, match="swap"):
        guard(BASE, BASE, 0, 0)


@pytest.mark.parametrize("change,rss,elapsed", [
    (dict(swap=3), 0, 0), (dict(available=4095), 0, 0), (dict(pressure=2), 0, 0),
    (dict(load=6), 0, 0), (dict(load=float("nan")), 0, 0), ({}, 2000, 0), ({}, 0, 30),
])
def test_first_guard(change, rss, elapsed):
    guard = m.RunGuard(2)
    current = BASE | change
    with pytest.raises(RuntimeError):
        guard(current, current, rss, elapsed)
    assert guard.floor is None


@pytest.mark.parametrize("bad_digest", [True, False])
def test_locked_run_releases_on_error(clock, monkeypatch, bad_digest):
    p = m.pilot
    path = p.ROOT / "fixture"
    path.write_bytes(b"x")
    digest = p.hashlib.sha256(b"x").hexdigest()
    monkeypatch.setattr(p, "MODELS", {"test": (path.name, "bad" if bad_digest else digest)})
    monkeypatch.setattr(p, "HASHES", {})
    monkeypatch.setattr(p, "time", m.time)
    monkeypatch.setattr(p, "guard", m.RunGuard(2))
    monkeypatch.setattr(p, "run", lambda *_: pytest.fail("unexpected worker"))
    loads = iter([3, 2] + [3] * 9 + [3] * 10 + [4])

    def sample():
        with (p.ROOT / "pilot.lock").open() as other, pytest.raises(BlockingIOError):
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return dict(BASE, load=next(loads))

    monkeypatch.setattr(p, "sample", sample)
    error = ValueError if bad_digest else RuntimeError
    with pytest.raises(error, match="digest mismatch" if bad_digest else "load"):
        p.main(["--model", "test", "--question", "1", "--diagnostic-512"])
    assert sum(clock) == (10 if bad_digest else 20)
    with (p.ROOT / "pilot.lock").open() as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
