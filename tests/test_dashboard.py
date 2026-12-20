import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import dashboard

NOW = datetime.fromtimestamp(1797746400, timezone.utc)
ROW = json.loads(Path("fixtures/dashboard.json").read_bytes())[0]


def parse(*rows, local=False):
    return dashboard.devices(json.dumps(rows), NOW, local=local)


def test_v1_and_v2():
    v1 = {k: ROW[k] for k in ("node", "schema", "observed", "cpu_bp", "memory_bytes", "root_bytes", "network_bps", "uptime_s")}
    v1.update(schema=1, node="vps", memory_bytes=None)
    sample = parse(v1, dict(ROW, node="mac"))
    assert sample["vps"].observed_at == NOW
    assert dashboard.available_mib(sample["vps"].memory_bytes) is None
    assert dashboard.available_mib(sample["mac"].memory_bytes) == 4578
    assert dashboard.available_mib((2**20, 2**20 - 1)) == 0
    with pytest.raises(ValueError):
        parse(dict(v1, swap_bytes=None))
    with pytest.raises(ValueError):
        parse(dict(v1, schema=2))


@pytest.mark.parametrize("changes", [
    {"schema": True}, {"node": "unexpected"}, {"schema": 3}, {"observed": 1699999999},
    {"observed": ROW["observed"] + 1}, {"observed": ROW["observed"] * 1000},
    {"cpu_bp": True}, {"uptime_s": ROW["observed"] + 1}, {"extra": 1},
    {"cpu_bp": None, "uptime_s": None, "memory_bytes": None},
    {"memory_bytes": [0, 0]}, {"root_bytes": [1, 2]}, {"memory_bytes": [2**53, 0]},
    {"network_bps": [1, -1]}, {"swap_bytes": [3, 2]}, {"load_x100": [1, 2]},
    {"psi_bp": dict(ROW["psi_bp"], io=[1]*5)}, {"temp_dc": 1501},
    {"mem_pressure": "bad"}, {"thermal": "bad"}, {"cpu_limit_pct": 101},
])
def test_invalid(changes):
    with pytest.raises(ValueError):
        parse(dict(ROW, **changes), local=True)


def test_fail_closed():
    for raw in ("null", "[]", "{}", "[null]", '[{"x":1,"x":1}]', " " * 8193):
        with pytest.raises(ValueError):
            dashboard.devices(raw, NOW)
    with pytest.raises(ValueError):
        parse(ROW)
    with pytest.raises(ValueError):
        parse(ROW, dict(ROW, cpu_bp=99), local=True)


def test_fixed_transport(monkeypatch):
    commands = []
    response = {"origin": dashboard._ORIGIN, "result": "[]"}

    def run(cmd, **kwargs):
        commands.append(cmd)
        assert kwargs["timeout"] == 10 and not kwargs.get("shell")
        return SimpleNamespace(stdout=json.dumps({"success": True, "data": response}))

    monkeypatch.setattr(dashboard.subprocess, "run", run)
    with pytest.raises(ValueError):
        dashboard.read_machines("--help")
    assert dashboard.read_machines("t1") == "[]"
    assert len(commands) == 2 and commands[0][-2:] == ["tab", "t1"]
    assert commands[1][-4:-1] == ["--pin-tab", "eval", "--isolated"]
    assert commands[1][-1].count('fetch("/api/v1/machines"') == 1
    response.update(origin="https://example.org/")
    with pytest.raises(ValueError):
        dashboard.read_machines("t1")
    response.update(origin=dashboard._ORIGIN, result=None)
    with pytest.raises(ValueError):
        dashboard.read_machines("t1")


def test_future_second_never_rounds_down_to_now():
    raw = json.dumps([dict(ROW, observed=32503680000)])
    for now in ("2999-12-31T23:59:59.999999Z", NOW.replace(tzinfo=None)):
        with pytest.raises(ValueError):
            dashboard.devices(raw, now, local=True)
