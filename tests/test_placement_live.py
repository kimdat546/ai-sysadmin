"""CLI integration with synthetic evidence only; a default fetch tripwire guards every test."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from app import capacity_mcp, machine_capacity as mc, placement_priority as pp

NOW = 1_800_000_000
FILE = Path(__file__).resolve().parents[1] / "fixtures/machine-capacity-v1.example.json"
Q = "Tác vụ 4 GB RAM trong 30 phút nên chạy ở đâu, có phát sinh chi phí không?"
FLAGS = ["--kind", "repo-job", "--repo", "public", "--sensitive", "no", "--internal-network", "no"]
LIVE = ["--mcp-url", "fake-for-injected-reader", "--allow-network"]


@pytest.fixture(autouse=True)
def fetch(monkeypatch):
    trap = Mock(side_effect=AssertionError("unexpected MCP read"))
    monkeypatch.setattr(capacity_mcp, "fetch", trap)
    monkeypatch.setattr(pp.time, "time", lambda: NOW)
    return trap


def fixture():
    raw = json.loads(FILE.read_bytes())
    # Only VPS can fit 4 GB plus reserve; no machine can fit 4 GiB plus reserve.
    raw["machines"][2]["latest"]["ram_available_bytes"] = 4800 * 2**20
    return mc.parse(json.dumps(raw))


def call(capsys, args, expect=0):
    assert pp.main(args) == expect
    got = json.loads(capsys.readouterr().out)
    assert got["execution_authorized"] is False
    return got


def test_mcp_ok_or_private_cache(capsys, fetch):
    fetch.side_effect = None
    fetch.return_value = fixture()
    out = call(capsys, [Q, *FLAGS, *LIVE, "--docker-credit-usd", "0"])
    fetch.assert_called_once_with(LIVE[1], allow_network=True)
    assert out["source"] == "mcp_or_private_cache" and "machine_evidence_error" not in out
    assert out["recommendation"] == pp.GH
    assert next(s for s in out["sites"] if s["site"] == "vps")["status"] == "suitable"


@pytest.mark.parametrize(("error", "code"), [(capacity_mcp.Unavailable("rate_limited"), "rate_limited"),
                                             (capacity_mcp.Unavailable("do-not-echo"), "mcp_unavailable"),
                                             (OSError("do-not-echo"), "mcp_unavailable")])
def test_mcp_failure_keeps_clouds_and_no_retry(capsys, fetch, error, code):
    fetch.side_effect = error
    out = call(capsys, [Q, *FLAGS, *LIVE, "--docker-credit-usd", "0"], 3)
    fetch.assert_called_once_with(LIVE[1], allow_network=True)
    assert out["source"] == "mcp_or_private_cache" and out["machine_evidence_error"] == code
    assert out["recommendation"] == pp.GH and out["local_machine_rental"] is None
    machines = [r for r in out["sites"] if r["site"] in mc.ROSTER]
    assert len(machines) == 3 and all(r["status"] == "unknown" and code in r["reason"] for r in machines)
    for marker in ("do-not-echo", LIVE[1]):
        assert marker not in json.dumps(out) and marker not in pp.render(out)


def test_network_opt_in_mandatory(capsys, fetch):
    out = call(capsys, [Q, *FLAGS, *LIVE[:2]], 3)
    fetch.assert_not_called()
    assert out["machine_evidence_error"] == "network_disabled" and out["source"] == "none"
    assert "--allow-network" in pp.render(out)


@pytest.mark.parametrize("opts", [
    [*LIVE, "--file", str(FILE)], [*LIVE, "--replay-at", str(NOW)], ["--allow-network"],
    ["--file", str(FILE), "--allow-network"], [*LIVE, "--minutes", "30"], [*LIVE, "--ram-mb", "4000"],
])
def test_source_and_quantity_conflicts_fail_before_read(capsys, fetch, opts):
    assert call(capsys, [Q, *FLAGS, *opts], 2)["error"] == "invalid_input"
    fetch.assert_not_called()


def test_missing_explicit_flags_not_guessed_from_question(capsys, fetch):
    out = call(capsys, [Q, *LIVE])
    assert out["scope"] == "missing_input" and out["recommendation"] is None
    for flag in ("--kind", "--repo", "--sensitive", "--internal-network"):
        assert any(flag in q for q in out["questions"])
    assert not any("--minutes" in q or "--ram-mb" in q for q in out["questions"])
    assert "thiếu báo cáo" not in pp.render(out)
    fetch.assert_not_called()


@pytest.mark.parametrize("opts", [[], ["--requests-per-day", "100"], ["--worker-cpu-ms", "5"]])
def test_worker_missing_inputs_not_read(capsys, fetch, opts):
    out = call(capsys, ["--kind", "http", "--repo", "none", "--sensitive", "no", "--internal-network", "no",
                        "--ram-mb", "64", "--minutes", "1", *opts, *LIVE])
    assert out["scope"] == "missing_input"
    for flag in ("--requests-per-day", "--worker-cpu-ms"):
        assert any(flag in q for q in out["questions"]) == (flag not in opts)
    fetch.assert_not_called()


@pytest.mark.parametrize("sizes", [["4 GiB trong 61 phút"], ["--ram-mb", "4096", "--minutes", "61"]])
def test_duration_out_of_scope_without_fetch(capsys, fetch, sizes):
    out = call(capsys, [*sizes, *FLAGS, *LIVE])
    assert out["scope"] == "unsupported_duration" and out["source"] == "none"
    fetch.assert_not_called()


@pytest.mark.parametrize(("extra", "prefix"), [(["--docker-credit-usd", "NaN"], [Q]),
                                              ([], [Q + " secret và mạng nội bộ"]),
                                              (["--ram-mb", "-1", "--minutes", "30"], []),
                                              (["--ram-mb", "do-not-echo", "--minutes", "30"], [])])
def test_invalid_options_do_not_fetch(capsys, fetch, extra, prefix):
    assert call(capsys, [*prefix, *FLAGS, *LIVE, *extra], 2)["error"] == "invalid_input"
    fetch.assert_not_called()


@pytest.mark.parametrize(("unit", "size", "fits"), [("GB", 4_000_000_000, True), ("GiB", 4_294_967_296, False)])
def test_question_bytes_reach_actual_machine_advice(capsys, fetch, monkeypatch, unit, size, fits):
    fetch.side_effect = None
    fetch.return_value = fixture()
    spy = Mock(wraps=mc.advise)
    monkeypatch.setattr(mc, "advise", spy)
    out = call(capsys, [f"4 {unit} trong nửa giờ", *FLAGS, *LIVE, "--docker-credit-usd", "0"])
    demand = spy.call_args.args[1]
    assert demand.ram_bytes == size and demand.minutes == 30
    assert (next(s for s in out["sites"] if s["site"] == "vps")["status"] == "suitable") == fits


def test_file_with_flags_or_question_same_result(capsys, fetch):
    args = [*FLAGS, "--file", str(FILE), "--replay-at", str(NOW)]
    old = call(capsys, [*args, "--ram-mb", "4000", "--minutes", "30"])
    assert old["source"] == "offline_file"
    assert call(capsys, [Q, *args]) == old
    fetch.assert_not_called()
