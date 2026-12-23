import json
import re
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
    assert out["local_machine_rental"] is None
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


@pytest.mark.parametrize("minutes,qualified", [(30, True), (60, True), (61, False), (180, False)])
def test_duration_changes_pressure_gate_not_authority(packet, minutes, qualified):
    for i, row in enumerate(packet["machines"]):
        row["latest"]["ram_available_bytes"] = (8 - i) * 2**30
        row["window_24h"]["observations"]["ram_available_min_bytes"] = 5 * 2**30
    mac, pc, vps = (r["window_24h"] for r in packet["machines"])
    mac.update(pressure_at_reference="high", window_pressure="high", pressure_reasons=["minimum free disk < 20 GB"])
    pc.update(pressure_at_reference="medium", window_pressure="medium")
    out = answer(packet, q=Q.replace("30 phút", f"{minutes} phút"))
    assert out["ranking"] == (["vps", "thinkpad-e480", "mac"] if qualified else ["vps", "thinkpad-e480"])
    assert out["candidates"][0]["tentative"] is qualified
    assert "áp lực xấu nhất trong 24 giờ: cao" in out["text"] and "đĩa từng còn dưới 20 GB" in out["text"]
    assert "CPU đã dùng 15%" in out["text"] and "đĩa trống 96,63 GB" in out["text"]
    assert "selected" not in out and not out["reserved"] and not out["execution_authorized"]


@pytest.mark.parametrize(("root", "accepted"), [(20_000_000_000, True), (19_999_999_999, False), (None, False)])
@pytest.mark.parametrize("minutes", [60, 61])
def test_disk_exact_threshold_and_null(packet, root, accepted, minutes):
    m = packet["machines"][0]
    m["latest"].update(ram_available_bytes=7 * 2**30, root_available_bytes=root,
                       reasons=["missing_or_invalid_root_available"] if root is None else [])
    m["window_24h"]["observations"]["ram_available_min_bytes"] = 5 * 2**30
    out = answer(packet, q=Q.replace("30 phút", f"{minutes} phút"))
    assert out["candidates"][0]["root_available_bytes"] == root
    assert out["candidates"][0]["tentative"] is accepted


@pytest.mark.parametrize("field", ["pressure_at_reference", "window_pressure"])
@pytest.mark.parametrize("band", ["high", "unknown"])
def test_long_work_rejects_either_historical_band(packet, field, band):
    m = packet["machines"][0]
    m["latest"]["ram_available_bytes"] = 7 * 2**30
    m["window_24h"]["observations"]["ram_available_min_bytes"] = 5 * 2**30
    m["window_24h"][field] = band
    assert answer(packet)["ranking"] == ["mac"]
    assert answer(packet, q=Q.replace("30 phút", "3 giờ"))["ranking"] == []


def test_short_policy_orders_unknown_between_medium_and_high(packet):
    for m, band in zip(packet["machines"], ("high", "unknown", "medium"), strict=True):
        m["latest"]["ram_available_bytes"] = 7 * 2**30
        m["window_24h"]["pressure_at_reference"] = band
    assert answer(packet)["ranking"] == ["vps", "thinkpad-e480", "mac"]
    # In a partial window the reference can be unknown while a high warning is observed.
    packet["machines"][0]["window_24h"].update(pressure_at_reference="unknown", window_pressure="high")
    assert answer(packet)["ranking"] == ["vps", "thinkpad-e480", "mac"]


def test_long_needs_corroborated_minimum_and_short_warns(packet):
    m = packet["machines"][0]
    m["latest"]["ram_available_bytes"] = 7 * 2**30
    assert answer(packet)["ranking"] == ["mac"]
    assert "đọc lại số liệu ngay trước khi chạy" in answer(packet)["text"]
    q = Q.replace("30 phút", "3 giờ")
    assert not answer(packet, q=q)["ranking"]
    minimum = answer(packet)["required_with_headroom_bytes"]
    m["window_24h"]["observations"]["ram_available_min_bytes"] = minimum
    assert answer(packet, q=q)["ranking"] == ["mac"]
    m["window_24h"]["coverage"]["occupied_5m_slots"] = 287
    assert not answer(packet, q=q)["ranking"]
    assert answer(packet)["ranking"] == ["mac"]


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


def test_consult_three_hours_same_as_180_minutes(packet, tmp_path, capsys):
    from app import consult
    m = packet["machines"][0]
    m["latest"]["ram_available_bytes"] = 6 * 2**30
    m["window_24h"]["observations"]["ram_available_min_bytes"] = 5 * 2**30
    m["window_24h"].update(pressure_at_reference="high", window_pressure="high",
                           pressure_reasons=["minimum free disk < 20 GB"])
    path = tmp_path / "synthetic.json"
    path.write_text(json.dumps(packet))
    for duration, ranked in [("30 phút", ["mac"]), ("3 giờ", []), ("180 phút", [])]:
        question = Q.replace("30 phút", duration)
        assert consult.main([question, "--machine-capacity", str(path), "--now", "2027-01-15T08:00:00Z"]) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["ranking"] == ranked
        assert out["text"] == answer(packet, q=question)["text"]


@pytest.mark.parametrize(("wire", "code"), [
    ("minimum free disk < 50 GB", "disk_lt50"), ("peak memory used ≥ 85%", "ram_ge85"),
    ("peak memory used ≥ 70%", "ram_ge70"), ("swap used ≥ 25% of contemporaneous total", "swap_quarter"),
    ("swap used ≥ 256 MiB", "swap_256mib"), ("macOS memory pressure 2 ≥ warn", "mac_memory"),
    ("macOS thermal state 2 ≥ serious", "mac_thermal_serious"), ("macOS thermal state fair", "mac_thermal_fair"),
    ("peak CPU temperature °C 87.5 ≥ 80", "temp_medium"), ("peak PSI io some % 25 ≥ 20", "psi_io_high"),
    ("peak PSI memory some % 1.1 ≥ 1", "psi_memory_medium"), ("peak CPU temperature °C 200 ≥ 90", "other"),
    ("CPU speed limit 100% < 100", "other"), ("arbitrary string", "other"),
])
def test_reason_projection_is_finite(packet, wire, code):
    packet["machines"][0]["window_24h"]["pressure_reasons"] = [wire]
    assert answer(packet)["candidates"][0]["pressure_reasons"] == [code]

@pytest.mark.parametrize("candidate_ids", [[], ["mac"], ["thinkpad-e480"], ["vps"], list(mc.ROSTER)])
def test_local_machine_rental_is_not_a_provider_quote(packet, candidate_ids):
    for machine in packet["machines"]:
        if machine["machine_id"] in candidate_ids:
            machine["latest"]["ram_available_bytes"] = 6 * 2**30
    out = answer(packet)
    assert set(out["ranking"]) == set(candidate_ids)
    assert out["cost"] == packet["cost"] == {"status": "unknown", "incremental_usd": None}
    assert out["quota"] == packet["quota"] == {"status": "unknown"}
    assert out["reserved"] is out["execution_authorized"] is False and "selected" not in out
    text = out["text"]
    assert "Chưa rõ chi phí và quota" not in text
    assert "miễn phí" not in text.lower()
    assert not re.search(r"\d[\d., ]*\s*(?:đồng|VND|USD|đ(?!\w)|₫|\$)", text, re.I)
    if candidate_ids:
        assert out["local_machine_rental"] == {
            "status": "no_additional_rental",
            "machine_ids": out["ranking"],
            "source": {"kind": "owner_confirmation", "date": "2026-12-23"},
            "excludes": ["electricity", "paid_services_called_by_task"],
        }
        assert "Không phát sinh tiền thuê máy thêm" in text
        assert "Tiền điện chưa đo" in text and "dịch vụ trả phí" in text
    else:
        assert out["local_machine_rental"] is None
        assert "tiền thuê" not in text.lower()


def test_local_policy_cannot_enter_wire_format(packet):
    with pytest.raises(ValueError):
        answer({**packet, "local_machine_rental": {"status": "no_additional_rental"}})
    packet["machines"][-1]["machine_id"] = "synthetic-other"
    packet["machines"][-1]["window_24h"]["machine_id"] = "synthetic-other"
    with pytest.raises(ValueError):
        answer(packet)


@pytest.mark.parametrize("enough", [True, False])
def test_both_capacity_clis_share_rental_conclusion(packet, tmp_path, capsys, enough):
    from app import consult
    if enough:
        packet["machines"][2]["latest"]["ram_available_bytes"] = 6 * 2**30
    path = tmp_path / "capacity.json"
    path.write_text(json.dumps(packet))
    direct = [Q, "--file", str(path), "--replay-at", str(NOW)]
    shared = [Q, "--machine-capacity", str(path), "--now", "2027-01-15T08:00:00Z"]
    assert mc.main(direct) == 0
    result = json.loads(capsys.readouterr().out)
    assert consult.main(shared) == 0
    via_consult = json.loads(capsys.readouterr().out)
    assert result["local_machine_rental"] == via_consult["local_machine_rental"]
    assert (result["local_machine_rental"] is not None) == enough
    assert mc.main([*direct, "--text"]) == 0
    direct_text = capsys.readouterr().out
    assert consult.main([*shared, "--text"]) == 0
    assert capsys.readouterr().out == direct_text == result["text"] + "\n"
