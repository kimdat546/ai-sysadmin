import json

import pytest

from evaluations import e480_idle as d


@pytest.mark.parametrize("change,reason", [
    (dict(ram=3583), "MemAvailable"),
    (dict(swap=4), "swap_used"),
    (dict(pswpin=4, paging=9), "paging"),
    (dict(pswpout=6, paging=9), "paging"),
    (dict(pressure=101), "memory_some_total"),
    (dict(psi=[0, 0, .01]), "memory_some_avg10"),
])
def test_failure_sample(change, reason, monkeypatch, capsys):
    base = dict(ram=3584, swap=0, pswpin=3, pswpout=5, paging=8, pressure=100,
                psi=[0, 0, 0], load=.2, disk=20, temp=45)
    samples = iter([base, base | change])
    probes = []
    monkeypatch.setattr(d.e, "sample", lambda: next(samples))
    monkeypatch.setattr(d.e, "health", lambda: probes.append(True))
    monkeypatch.setattr(d, "sleep", lambda _: None)
    with pytest.raises(RuntimeError):
        d.window(300)
    row = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert row["conditions"] == [reason] and row["sample"] == base | change
    assert row["delta"] == {k: change.get(k, v)-v for k, v in base.items()
                            if k in ("swap", "pswpin", "pswpout", "pressure")}
    assert probes == [True]


def test_payload():
    for recovery in (True, False):
        code = d.script(recovery)
        compile(code, "<checks>", "exec")
        assert ("window(300, base)" in code) != recovery
        assert all(x not in code for x in ("gguf", "worker", "resume", "O_APPEND", "systemd-run"))


def test_keep_recovery_reference(monkeypatch, capsys):
    base = dict(ram=4100, swap=0, pswpin=3, pswpout=5, paging=8, pressure=100,
                psi=[0, 0, 0], load=.2, disk=20, temp=45)
    monkeypatch.setattr(d.e, "sample", lambda: base | dict(pressure=101))
    monkeypatch.setattr(d.e, "health", lambda: pytest.fail("probe after stop"))
    with pytest.raises(RuntimeError, match="memory"):
        d.window(300, base)
    assert json.loads(capsys.readouterr().out)["delta"]["pressure"] == 1


def test_probe_time_does_not_extend_idle(monkeypatch, capsys):
    now = 0

    def advance(seconds):
        nonlocal now
        now += seconds

    monkeypatch.setattr(d, "monotonic", lambda: now)
    monkeypatch.setattr(d, "sleep", advance)
    monkeypatch.setattr(d.e, "health", lambda: advance(.1))
    monkeypatch.setattr(d.e, "sample", lambda: dict(
        ram=4096, swap=0, pswpin=0, pswpout=0, paging=0, pressure=10,
        psi=[0, 0, 0], load=.1, disk=20, temp=45))
    d.window(300)
    output = capsys.readouterr().out
    assert now == 300 and output.count("probes ok") == 30
    assert output.count('"sample"') == 301
