"""Exercise the ordinary offline consult CLI with Infrastructure's public synthetic export."""
import json
from pathlib import Path

import pytest

from app import consult

EXAMPLE = Path(__file__).resolve().parents[1] / "fixtures/machine-evidence-v1.example.json"
NOW = "2027-01-15T08:00:00Z"
QUESTION = "Tác vụ 4 GB RAM trong 30 phút nên chạy ở đâu, có phát sinh chi phí không?"


@pytest.fixture
def packet():
    return json.loads(EXAMPLE.read_bytes())


@pytest.fixture
def ask(tmp_path, capsys):
    def run(packet, *, question=QUESTION, now=NOW, code=0, extra=()):
        path = tmp_path / "example.json"
        path.write_text(packet if isinstance(packet, str) else json.dumps(packet))
        assert consult.main([question, "--now", now, "--machine-evidence", str(path), *extra]) == code
        out = json.loads(capsys.readouterr().out)
        assert not out["executed"] and not out["model_called"]
        assert out["reserved"] is False and out["execution_authorized"] is False
        return out
    return run


@pytest.mark.parametrize(("unit", "size", "required"), [("GB", 4_000_000_000, 4578),
                                                        ("GiB", 4_294_967_296, 4916)])
def test_canonical_fixture_and_existing_headroom(packet, ask, unit, size, required):
    out = ask(packet, question=QUESTION.replace("GB", unit))
    assert out["decision"] == "queue" and not out["ranking"] and out["selected"] is None
    assert out["cost"] == {"status": "unknown", "incremental_usd": None}
    assert out["job"]["ram_bytes"] == size and out["job"]["minutes"] == 30
    assert out["job"]["required_mib_with_headroom"] == required
    assert [c["id"] for c in out["candidates"]] == ["mac", "thinkpad-e480", "vps"]
    for candidate in out["candidates"]:
        assert not candidate["eligible"] and "ram_unknown" in candidate["reasons"]
        w = candidate["window_24h"]
        assert not w["reasons"] and w["ram_meets_request"] is True
        assert w["ram_meets_request_with_headroom"] is False
        assert w["cpu_used_avg_pct"] == 15 and w["ram_available_min_bytes"] == 2**32
    assert "Chi phí phát sinh chưa rõ" in out["text"] and "CPU đã dùng" in out["text"]


def test_split_gb_gib_and_no_machine_has_enough(packet, ask):
    for row in packet["machines"]:
        row["observations"]["ram_available_min_bytes"] = 4_000_000_000
    assert all(c["window_24h"]["ram_meets_request"] for c in ask(packet)["candidates"])
    out = ask(packet, question=QUESTION.replace("GB", "GiB"))
    assert all(c["window_24h"]["ram_meets_request"] is False for c in out["candidates"])
    assert "thấp hơn mức RAM yêu cầu" in out["text"] and out["selected"] is None
    for row in packet["machines"]:
        row["observations"]["ram_available_min_bytes"] = 6 * 2**30
    better = ask(packet)
    assert all(c["window_24h"]["ram_meets_request_with_headroom"] for c in better["candidates"])
    assert better["selected"] is None and better["cost"]["incremental_usd"] is None


@pytest.mark.parametrize("field", ["cpu_avg_pct", "ram_available_min_bytes", "ram_total_max_bytes", "cpu_ram_slots"])
def test_null_is_not_zero(packet, ask, field):
    packet["machines"][0]["observations"][field] = None
    out = ask(packet)
    w = out["candidates"][0]["window_24h"]
    assert w["ram_meets_request"] is None and "cpu_ram" in w["reasons"]
    assert "thiếu hoặc mâu thuẫn số đo CPU/RAM" in out["text"]
    if field == "cpu_avg_pct":
        assert w["cpu_used_avg_pct"] is None
    if field == "ram_available_min_bytes":
        assert w[field] is None and "RAM khả dụng thấp nhất 24 giờ chưa rõ" in out["text"]


@pytest.mark.parametrize(("off", "now", "expected"), [(0, "2027-01-15T08:05:00Z", True),
                                                     (0, "2027-01-15T08:05:00.000001Z", False),
                                                     (-1, "2027-01-15T08:05:00Z", False),
                                                     (0, "2027-01-15T07:59:59Z", False)])
def test_read_against_independent_clock(packet, ask, off, now, expected):
    packet["query_cutoff_utc_s"] += off
    packet["machines"][0]["latest_in_window_utc_s"] += off
    out = ask(packet, now=now)
    w = out["candidates"][0]["window_24h"]
    assert w["ram_meets_request"] is (True if expected else None)
    if not expected:
        assert "cũ" in out["text"]


@pytest.mark.parametrize(("field", "value"), [("reason", "expected_node_absent"), ("samples", None),
                                            ("occupied_5m_slots", 287), ("max_gap_s", 421),
                                            ("distinct_samples", 287)])
def test_coverage_does_not_default_to_ok(packet, ask, field, value):
    packet["machines"][0]["coverage"][field] = value
    row = ask(packet)["candidates"][0]["window_24h"]
    assert row["ram_meets_request"] is None and "coverage" in row["reasons"]


def test_missing_machine_window_and_provisional_fleet(packet, ask):
    packet["window"]["provisional"] = True
    row = packet["machines"][1]
    row.update(latest_in_window_utc_s=None, cpu_ram_evidence="insufficient", pressure_at_reference="unknown",
               window_pressure="unknown", evidence_holds=["window_incomplete", "missing_cpu_ram_evidence"])
    row["coverage"] = dict.fromkeys(row["coverage"])
    row["coverage"]["reason"] = "expected_node_absent"
    row["observations"] = dict.fromkeys(row["observations"])
    out = ask(packet)
    assert all("coverage" in c["window_24h"]["reasons"] for c in out["candidates"])
    assert "chưa chứng minh đủ 288 ô" in out["text"] and "chưa rõ" in out["text"]


@pytest.mark.parametrize(("where", "key", "bad"), [
    ("root", "version", 2), ("root", "version", True), ("root", "version", 1.0),
    ("root", "reserved", 0), ("root", "execution_authorized", True), ("root", "kind", "v2"),
    ("window", "slot_s", 5), ("window", "duration_s", "86400"), ("window", "required_slots", 289),
    ("row", "machine_id", "rogue"), ("row", "machine_id", "vps"), ("row", "evidence_holds", ["override"]),
    ("obs", "ram_available_min_bytes", False), ("obs", "ram_available_min_bytes", 4.0),
    ("obs", "ram_allocatable_bytes", 10), ("obs", "ram_available_min_mib", 4096),
    ("obs", "cpu_avg_pct", 110), ("obs", "cpu_avg_pct", True), ("cost", "incremental_usd", 0),
])
def test_bad_schema_and_units(packet, ask, where, key, bad):
    target = {"root": packet, "window": packet["window"], "row": packet["machines"][0],
              "obs": packet["machines"][0]["observations"], "cost": packet["cost"]}[where]
    target[key] = bad
    assert ask(packet, code=2)["kind"] == "abstain"


def test_ambiguous_export_rejected_without_echo_and_no_sidecar(packet, ask):
    raw = EXAMPLE.read_text().replace('"source":', '"source":"privateMarker","source":')
    out = ask(raw, code=2)
    assert "privateMarker" not in out["text"]
    assert ask(packet, code=2, extra=("--finance", "missing"))["reason"] == "unsupported_evidence_combination"
    assert ask(packet, code=2, question="Máy nào đang có sự cố?")["kind"] == "abstain"
    packet["machines"][0]["pressure_reasons"] = ["privateMarker"]
    assert "privateMarker" not in json.dumps(ask(packet))


def test_pressure_and_zero_preserved(packet, ask):
    row = packet["machines"][0]
    row["observations"]["ram_available_min_bytes"] = 0
    row["window_pressure"] = row["pressure_at_reference"] = "high"
    out = ask(packet)["candidates"][0]["window_24h"]
    assert out["ram_available_min_bytes"] == 0 and out["window_pressure"] == "high"
    assert "pressure" in out["reasons"] and out["ram_meets_request"] is None
