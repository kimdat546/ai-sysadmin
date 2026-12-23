import json
from pathlib import Path

import pytest

from app import machine_capacity as mc

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/machine-capacity-v1.example.json"
NOW = 1_800_000_000
Q = "Tác vụ 4 GB RAM trong 30 phút nên chạy ở đâu, có phát sinh chi phí không?"


@pytest.fixture
def packet():
    return json.loads(FIXTURE.read_bytes())


def answer(packet, at=NOW, q=Q):
    return mc.advise(mc.parse(json.dumps(packet)), q, now=at)


def test_original_fixture_and_boundary(packet):
    out = answer(packet)
    assert out["ranking"] == [] and out["requested_bytes"] == 4_000_000_000
    assert out["required_with_headroom_bytes"] == 4578 * 2**20
    assert out["quota"] == {"status": "unknown"} and out["cost"]["incremental_usd"] is None
    assert "selected" not in out and not out["execution_authorized"] and not out["reserved"]
    assert "Chưa rõ chi phí và quota" in out["text"]
    for m in packet["machines"]:
        m["latest"]["ram_available_bytes"] = 4578 * 2**20
    gib = answer(packet, q=Q.replace("GB", "GiB"))
    assert gib["ranking"] == [] and gib["requested_bytes"] == 2**32
    assert gib["required_with_headroom_bytes"] == 4916 * 2**20
    assert answer(packet, NOW+420)["ranking"] == list(mc.ROSTER)
    for delta, expected in [(-1, "missing"), (421, "stale")]:
        out = answer(packet, NOW+delta)
        assert not out["ranking"] and all(row["freshness"] == expected for row in out["candidates"])
        assert (out["candidates"][0]["ram_available_bytes"] is not None) == (expected == "stale")


def test_ranking_prefers_corroboration_then_available(packet):
    for m in packet["machines"]:
        m["latest"]["ram_available_bytes"] = 6 * 2**30
    p = packet["machines"][1]
    p["window_24h"]["observations"]["ram_available_min_bytes"] = 5 * 2**30
    packet["machines"][2]["latest"]["ram_available_bytes"] += 1
    assert answer(packet)["ranking"] == ["thinkpad-e480", "vps", "mac"]
    p["window_24h"]["coverage"]["occupied_5m_slots"] = 287
    assert answer(packet)["ranking"] == ["vps", "mac", "thinkpad-e480"]


def test_null_missing_and_stale(packet):
    latest = packet["machines"][0]["latest"]
    latest.update(ram_available_bytes=None, reasons=["missing_or_invalid_ram_available"])
    row = answer(packet)["candidates"][0]
    assert row["ram_available_bytes"] is None and "thiếu RAM" in row["reason"]
    for k in ("age_s", "observed_utc_s", *mc.METRICS):
        latest[k] = None
    latest.update(freshness="missing", reasons=["no_status_row"])
    assert answer(packet)["candidates"][0]["freshness"] == "missing"
    p = packet["machines"][1]["latest"]
    p.update(observed_utc_s=NOW-1000, age_s=1000, freshness="stale", reasons=["stale_sample"])
    row = answer(packet)["candidates"][1]
    assert row["ram_available_bytes"] == 2**32 and not row["tentative"]


@pytest.mark.parametrize("edit", [
    lambda p: p.update(version=2), lambda p: p.update(version=True), lambda p: p.update(reserved=0),
    lambda p: p.update(execution_authorized=True), lambda p: p["machines"].pop(),
    lambda p: p["machines"].__setitem__(0, p["machines"][1]),
    lambda p: p["machines"][0]["window_24h"].update(machine_id="vps"),
    lambda p: p["machines"][0]["latest"].update(ram_available_bytes="100"),
    lambda p: p["machines"][0]["latest"].update(ram_available_mb=10),
    lambda p: p["machines"][0]["latest"].update(age_s=1),
    lambda p: p["machines"][0]["latest"].update(observed_utc_s=NOW+1),
    lambda p: p["machines"][0]["latest"].update(ram_available_bytes=2**35),
    lambda p: p["machines"][0]["latest"].update(reasons=["untrusted"]),
    lambda p: p["cost"].update(incremental_usd=0), lambda p: p["quota"].update(status="available"),
])
def test_invalid_contract(packet, edit):
    edit(packet)
    with pytest.raises(ValueError):
        answer(packet)


def test_duplicate_and_excess_size():
    text = FIXTURE.read_text()
    for bad in (text.replace('"version": 1', '"version": 2, "version": 1'), text + ' ' * 65536):
        with pytest.raises(ValueError):
            mc.parse(bad)


def test_pressure_before_ram_and_history(packet):
    for i, row in enumerate(packet["machines"]):
        row["latest"]["ram_available_bytes"] = (8 - i) * 2**30
    mac, pc, vps = (r["window_24h"] for r in packet["machines"])
    mac["pressure_at_reference"] = "high"
    pc["pressure_at_reference"] = "medium"
    vps["window_pressure"] = "high"
    out = answer(packet)
    assert out["ranking"] == ["vps", "thinkpad-e480"]
    assert not out["candidates"][0]["tentative"]
    assert "áp lực cao" in out["candidates"][0]["reason"]
    assert "CPU đã dùng 15%" in out["text"]
    assert "áp lực tại mốc đánh giá trung bình" in out["text"]
    assert "áp lực trong 24 giờ cao" in out["text"]
    pc["pressure_at_reference"] = "unknown"
    assert answer(packet)["ranking"] == ["vps", "thinkpad-e480"]
    assert "áp lực tại mốc đánh giá chưa rõ" in answer(packet)["text"]


@pytest.mark.parametrize(("unit", "divisor"), [("GB", 10**9), ("GiB", 2**30)])
def test_text_conservative_rounding_and_age(packet, unit, divisor):
    row = packet["machines"][0]
    required = answer(packet, q=Q.replace("GB", unit))["required_with_headroom_bytes"]
    # One byte below an exact integer boundary; do not round 4.999.. up to 5.00.
    row["latest"]["ram_available_bytes"] = divisor * 5 - 1
    row["window_24h"]["observations"]["ram_available_min_bytes"] = divisor * 4 - 1
    for delta, label in ((0, "mới"), (420, "mới"), (421, "đã cũ")):
        out = answer(packet, NOW + delta, Q.replace("GB", unit))
        text = out["text"]
        ceil = -(-(required * 100) // divisor)
        assert f"{ceil//100},{ceil%100:02d} {unit}" in text
        assert f"4,99 {unit}" in text and f"3,99 {unit}" in text
        assert f"{label}, {delta} giây" in text
        assert not any(raw in text for raw in ("MiB", " byte", "fresh", "stale", "missing"))
        assert out["candidates"][0]["ram_available_bytes"] == divisor * 5 - 1
        assert out["required_with_headroom_bytes"] == required
    row["latest"].update(dict.fromkeys(("age_s", "observed_utc_s", *mc.METRICS)))
    row["latest"].update(freshness="missing", reasons=["no_status_row"])
    text = answer(packet)["text"]
    assert "thiếu số đo, tuổi chưa rõ" in text and "CPU đã dùng chưa rõ" in text
    # Comparison uses exact bytes, not the display values.
    row = packet["machines"][1]
    row["latest"]["ram_available_bytes"] = required - 1
    assert "thinkpad-e480" not in answer(packet, q=Q.replace("GB", unit))["ranking"]
    row["latest"]["ram_available_bytes"] += 1
    assert "thinkpad-e480" in answer(packet, q=Q.replace("GB", unit))["ranking"]


def test_consult_uses_same_offline_advice_without_mcp(packet, tmp_path, capsys, monkeypatch):
    from app import capacity_mcp, consult
    monkeypatch.setattr(capacity_mcp, "fetch", lambda *a, **kw: pytest.fail("consult must stay offline"))
    args = [Q, "--machine-capacity", str(FIXTURE), "--now", "2027-01-15T08:00:00Z"]
    assert consult.main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert not result["executed"] and not result["execution_authorized"] and not result["reserved"]
    assert result["text"] == answer(packet)["text"]
    assert consult.main([*args, "--text"]) == 0
    assert capsys.readouterr().out.rstrip() == result["text"]
    assert consult.main([*args, "--finance", str(tmp_path / "do-not-read")]) == 2
    assert not json.loads(capsys.readouterr().out)["reserved"]
