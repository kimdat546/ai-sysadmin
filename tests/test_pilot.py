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


def test_cleanup_on_pressure(monkeypatch):
    from io import BytesIO
    from unittest.mock import Mock

    proc = Mock(stdout=BytesIO(), stderr=BytesIO(), pid=1)
    proc.poll.return_value = None
    base = dict(pressure=1, available=5000, swap=1, load=3)
    monkeypatch.setattr(p, "sample", Mock(side_effect=[base, base | {"pressure": 2}]))
    monkeypatch.setattr(p, "resident", Mock(side_effect=[1, 2]))
    monkeypatch.setattr(p.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(p.os, "set_blocking", Mock())
    proc.stdout.fileno = proc.stderr.fileno = lambda: 1
    stats = {}
    with pytest.raises(RuntimeError, match="pressure"):
        p.run("test", "llama-tokenize", "hello", [], base, stats)
    proc.kill.assert_called_once()
    proc.wait.assert_called_once()
    assert stats["peak"] == 3


def test_no_generation_on_overflow(monkeypatch, tmp_path):
    import hashlib
    import sys
    from unittest.mock import Mock

    (tmp_path / "tiny").write_bytes(b"x")
    monkeypatch.setattr(p, "ROOT", tmp_path)
    monkeypatch.setattr(p, "HASHES", {})
    monkeypatch.setattr(p, "MODELS", {"tiny": ("tiny", hashlib.sha256(b"x").hexdigest())})
    monkeypatch.setattr(sys, "argv", ["pilot", "--model", "tiny"])
    monkeypatch.setattr(p, "baseline", lambda: {})
    monkeypatch.setattr(p, "sample", lambda: {})
    monkeypatch.setattr(p.time, "sleep", lambda n: None)
    worker = Mock(return_value=json.dumps([1] * 1793))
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


@pytest.mark.parametrize("ticks,phase", [
    ([0, .23], "startup"),
    ([0, .01, .02, .05, .24], "interval"),
    ([0, .01, .02, .24], "sample"),
])
def test_monitor_lag(monkeypatch, ticks, phase):
    from unittest.mock import Mock

    proc = Mock(pid=1)
    proc.poll.return_value = None
    proc.stdout.read.return_value = proc.stderr.read.return_value = b""
    base = dict(pressure=1, available=5000, swap=1, load=3)
    monkeypatch.setattr(p, "sample", lambda: base.copy())
    monkeypatch.setattr(p, "resident", lambda pid: 1)
    monkeypatch.setattr(p.subprocess, "Popen", Mock(return_value=proc))
    monkeypatch.setattr(p.os, "set_blocking", Mock())
    monkeypatch.setattr(p, "time", Mock(monotonic=Mock(side_effect=ticks + [.35])))
    stats = {}
    with pytest.raises(RuntimeError, match="monitor lag"):
        p.run("test", "llama-tokenize", "hello", [], base, stats)
    assert stats["lag_phase"] == phase
    assert stats["sample_ms" if phase == "sample" else "gap_ms"] == 230
    if phase == "interval":
        assert stats["sample_ms"] == 40
    proc.kill.assert_called_once()
    proc.wait.assert_called_once()
