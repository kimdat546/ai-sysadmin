import json
import sqlite3
from contextlib import closing
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest

from app import advisor
from app.advisor import Job, Machine, evaluate, recommend, render_vi

NOW = datetime(2026, 12, 19, 6, 0, tzinfo=timezone.utc)
JOB = Job(ram_mib=4096, minutes=30)  # required 4096 + 820 = 4916 MiB


def machine(**over):
    base = {"id": "m1", "source": "fixture", "source_ref": "t", "observed_at": NOW - timedelta(minutes=5),
            "status": "online", "ram_available_mib": 8192, "window_minutes": 60, "access": "allow",
            "cost": {"basis": "fixed_sunk", "currency": "USD"}}
    base.update(over)
    return Machine.model_validate(base)


def reasons(**over):
    return evaluate(machine(**over), JOB, NOW)["reasons"]


def test_headroom_unit():
    assert JOB.required_mib == 4916


def test_sufficient_selected():
    r = recommend([machine()], JOB, NOW)
    assert r["decision"] == "recommend" and r["selected"] == "m1"
    assert r["executed"] is False and r["mode"] == "simulation"


@pytest.mark.parametrize("over,reason", [
    ({"ram_available_mib": None}, "ram_unknown"),
    ({"window_minutes": None}, "window_unknown"),
    ({"access": "unknown"}, "permission_unknown"),
    ({"access": "deny"}, "permission_denied"),
    ({"status": "unknown"}, "status_unknown"),
    ({"status": "offline"}, "status_offline"),
    ({"cost": {"basis": "unknown"}}, "cost_unknown"),
    ({"ram_available_mib": 4915}, "ram_insufficient"),
    ({"window_minutes": 29}, "window_too_short"),
    ({"observed_at": NOW - timedelta(hours=24, seconds=1)}, "stale"),
    ({"observed_at": NOW + timedelta(seconds=1)}, "future_observation"),
    ({"cost": {"basis": "metered", "currency": "USD", "rate_microunits_per_hour": 2}}, "over_budget"),
    ({"cost": {"basis": "metered", "currency": "EUR", "rate_microunits_per_hour": 0}}, "currency_mismatch"),
])
def test_rejections(over, reason):
    assert reason in reasons(**over)
    assert recommend([machine(**over)], JOB, NOW)["decision"] == "no_candidate"


def test_boundaries_are_inclusive():
    assert reasons(ram_available_mib=4916) == []
    assert reasons(window_minutes=30) == []
    assert reasons(observed_at=NOW - timedelta(hours=24)) == []
    metered0 = {"basis": "metered", "currency": "USD", "rate_microunits_per_hour": 0}
    assert reasons(cost=metered0) == []


def test_metered_rounds_up_and_budget_equal_allowed():
    job = Job(ram_mib=4096, minutes=30, max_cost_microunits=1)
    row = evaluate(machine(cost={"basis": "metered", "currency": "USD", "rate_microunits_per_hour": 1}), job, NOW)
    assert row["cost"]["estimate_microunits"] == 1 and row["eligible"]  # ceil(0.5)=1 == budget


def test_unknown_cost_never_zero():
    row = evaluate(machine(cost={"basis": "unknown"}), JOB, NOW)
    assert row["cost"]["estimate_microunits"] is None and not row["eligible"]
    assert "chưa rõ" in render_vi(recommend([machine(cost={"basis": "unknown"})], JOB, NOW))


def test_missing_data_all_reasons_reported():
    r = reasons(ram_available_mib=None, access="unknown", status="unknown", window_minutes=None,
                cost={"basis": "unknown"}, observed_at=NOW - timedelta(days=9))
    assert set(r) == {"ram_unknown", "permission_unknown", "status_unknown", "window_unknown", "cost_unknown", "stale"}


def test_ranking_cost_then_spare_then_id():
    free_small = machine(id="b", ram_available_mib=5000)
    free_big = machine(id="a", ram_available_mib=9000)
    paid = machine(id="c", cost={"basis": "metered", "currency": "USD", "rate_microunits_per_hour": 2})
    job = Job(ram_mib=4096, minutes=30, max_cost_microunits=10)
    assert recommend([paid, free_small, free_big], job, NOW)["selected"] == "a"
    assert recommend([paid], job, NOW)["selected"] == "c"


def test_validation_rejects_bad_input():
    with pytest.raises(ValueError):
        machine(observed_at=datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=7))))
    with pytest.raises(ValueError):
        machine(cost={"basis": "metered"})
    with pytest.raises(ValueError):
        machine(unexpected=1)
    with pytest.raises(ValueError):
        Job(ram_mib=0, minutes=30)
    with pytest.raises(ValueError):
        recommend([machine()], JOB, datetime(2026, 1, 1))


def test_fixture_scenarios_via_cli(capsys):
    args = ["--machines", "fixtures/machines.json", "--now", "2026-12-19T06:00:00Z", "--json"]
    assert advisor.main(args) == 0
    out = json.loads(capsys.readouterr().out)
    by = {c["id"]: c for c in out["candidates"]}
    assert out["ranking"] == ["demo-xeon", "demo-mini"]
    assert out["selected"] == "demo-xeon"  # same cost 0, larger spare
    assert by["demo-mini"]["eligible"] and by["demo-mini"]["ram_spare_mib"] == 204
    assert by["demo-stale"]["reasons"] == ["stale"]
    assert by["demo-unknown-ram"]["reasons"] == ["ram_unknown"]
    assert by["demo-unknown-cost"]["reasons"] == ["cost_unknown"]
    assert by["demo-denied"]["reasons"] == ["permission_denied"]
    assert by["demo-small"]["reasons"] == ["ram_insufficient"]
    assert by["demo-vps-metered"]["reasons"] == ["over_budget"]
    assert by["demo-vps-metered"]["cost"]["rate_microunits_per_hour"] == 50000
    assert out["job"]["ram_flag"] is None and out["job"]["ram_unit"] == "GiB"


def test_cli_metered_formula(capsys):
    assert advisor.main(["--machines", "fixtures/machines.json", "--minutes", "15",
                         "--now", "2026-12-19T06:00:00Z"]) == 0
    assert "0.050000 USD (50000 microunit)/giờ × 15 phút / 60" in capsys.readouterr().out


def test_ram_help(capsys):
    with pytest.raises(SystemExit) as exc:
        advisor.main(["--help"])
    assert exc.value.code == 0
    assert "--ram-gb nhận GiB (1 GiB = 1024 MiB)" in " ".join(capsys.readouterr().out.split())


def test_default_clock_makes_historical_fixture_stale(capsys, monkeypatch):
    monkeypatch.setattr(advisor, "now_utc", lambda: NOW + timedelta(days=2))
    assert advisor.main(["--machines", "fixtures/machines.json", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["decision"] == "no_candidate" and out["selected"] is None


def test_vietnamese_output(capsys):
    assert advisor.main(["--machines", "fixtures/machines.json", "--now", "2026-12-19T06:00:00Z"]) == 0
    text = capsys.readouterr().out
    assert "MÔ PHỎNG" in text and "Đề xuất chạy ở: demo-xeon" in text
    assert "dữ liệu cũ quá hạn" in text and "chưa rõ chi phí" in text and "MiB" in text


def test_cli_errors_exit_2(tmp_path, capsys):
    assert advisor.main(["--machines", str(tmp_path / "missing.json")]) == 2
    bad = tmp_path / "b.json"
    bad.write_text('{"machines": [], "machines": []}')
    assert advisor.main(["--machines", str(bad)]) == 2
    assert advisor.main(["--machines", "fixtures/machines.json", "--now", "2026-12-19T06:00:00"]) == 2
    assert advisor.main(["--machines", "fixtures/machines.json", "--ram-gb", "0"]) == 2
    assert advisor.main([]) == 2
    dup = json.loads(Path("fixtures/machines.json").read_text())
    dup["machines"].append(dup["machines"][0])
    d = tmp_path / "d.json"
    d.write_text(json.dumps(dup))
    assert advisor.main(["--machines", str(d), "--now", "2026-12-19T06:00:00Z"]) == 2


def test_history_append_only(tmp_path, capsys):
    db = tmp_path / "h.sqlite"
    base = ["--machines", "fixtures/machines.json", "--now", "2026-12-19T06:00:00Z", "--history", str(db)]
    assert advisor.main(base) == 0 and advisor.main(base + ["--minutes", "10081"]) == 2
    assert advisor.main(base + ["--minutes", "9999"]) == 0
    assert advisor.main(base) == 0
    capsys.readouterr()
    assert advisor.main(["--history", str(db), "--show-history"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows[1]["decision"] == "no_candidate" and rows[1]["selected"] is None
    assert [r["id"] for r in rows] == [1, 2, 3] and rows[0]["selected"] == "demo-xeon"


def test_no_execution_surface():
    import app.advisor as mod
    src = Path(mod.__file__).read_text()
    for banned in ("subprocess", "os.system", "socket", "urllib", "requests", "httpx"):
        assert banned not in src


@pytest.mark.parametrize("cost", [
    {"basis": "fixed_sunk", "currency": "USD", "rate_microunits_per_hour": 1},
    {"basis": "unknown", "currency": "USD", "rate_microunits_per_hour": 0},
    {"basis": "fixed_sunk", "fixed_monthly_microunits": 0},
    {"basis": "metered", "rate_microunits_per_hour": 1},
])
def test_conflicting_cost(cost):
    with pytest.raises(ValueError):
        machine(cost=cost)


def test_floor_and_max_duration():
    job = Job(ram_mib=1024, minutes=10080, headroom_percent=0)
    row = machine(window_minutes=10080, ram_available_mib=1280)
    result = recommend([row], job, NOW)
    assert result["selected"] == "m1"
    assert result["job"]["headroom_mib"] == 256
    assert "áp dụng 256 MiB" in render_vi(result)


def test_tie_and_monthly_fee():
    fee = {"basis": "fixed_sunk", "currency": "USD", "fixed_monthly_microunits": 1234567}
    result = recommend([machine(id="z"), machine(id="a", cost=fee)], JOB, NOW)
    assert result["ranking"] == ["a", "z"]
    text = render_vi(result)
    assert "Điện chưa rõ, phí tháng 1.234567 USD" in text
    assert "phí tháng chưa rõ" in text
    assert "áp dụng 820 MiB" in text and "thời gian cho phép 60 phút" in text


def test_fractional_freshness_edges():
    tick = timedelta(microseconds=1)
    assert reasons(observed_at=NOW + tick) == ["future_observation"]
    assert reasons(observed_at=NOW - timedelta(days=1) - tick) == ["stale"]


@pytest.mark.parametrize("flag", ["--ram-decimal-gb", "--ram-gib", "--ram-gb", None])
def test_ram_roundtrip(flag, tmp_path, capsys):
    db = tmp_path / "history.db"
    old = recommend([machine()], JOB, NOW)
    old["job"]["unit_note"] = advisor.RAM_UNIT_NOTE
    advisor.record_decision(db, old)
    path = tmp_path / "machines.json"
    path.write_text(advisor.MachineSet(machines=[machine(ram_available_mib=4578)]).model_dump_json())
    args = ["--machines", str(path), "--now", NOW.isoformat(), "--minutes", "30"]
    if flag:
        args.extend([flag, "4"])
    assert advisor.main(args + ["--json", "--history", str(db)]) == 0
    output = capsys.readouterr()
    assert bool(output.err) == (flag in (None, "--ram-gb"))
    if output.err:
        assert "4 GiB" in output.err and "--ram-decimal-gb" in output.err
    result = json.loads(output.out)
    job = result["job"]
    decimal = flag == "--ram-decimal-gb"
    assert result["selected"] == ("m1" if decimal else None)
    assert job["ram_flag"] == flag and job["ram_value"] == 4
    assert job["ram_unit"] == ("GB" if decimal else "GiB")
    assert job["ram_bytes"] == (4000000000 if decimal else 4294967296)
    assert (job["ram_mib"], job["headroom_mib"], job["required_mib_with_headroom"]) == (
        (3815, 763, 4578) if decimal else (4096, 820, 4916))
    assert advisor.main(args) == 0
    report = capsys.readouterr().out
    assert (flag or "Mặc định") in report and f"4 {job['ram_unit']} = {job['ram_bytes']} byte" in report
    assert advisor.main(["--history", str(db), "--show-history"]) == 0
    history = capsys.readouterr()
    assert not history.err
    assert [row["job"] for row in json.loads(history.out)] == [old["job"], job]


@pytest.mark.parametrize("flag", ["--ram-decimal-gb", "--ram-gib", "--ram-gb"])
def test_ram_errors(flag, capsys):
    args = ["--machines", "fixtures/machines.json", flag]
    for value in ["0", "-1", "2147483648"]:
        assert advisor.main(args + [value]) == 2
    for extra in [["4.5"]] + [["4", other, "4"] for other in
                             ("--ram-decimal-gb", "--ram-gib", "--ram-gb") if other != flag]:
        with pytest.raises(SystemExit) as error:
            advisor.main(args + extra)
        assert error.value.code == 2


@pytest.mark.parametrize("minutes,digits", [(1440, 21), (10080, 22)])
def test_history_large_estimate(minutes, digits, tmp_path):
    db = tmp_path / "history.db"
    cost = {"basis": "metered", "currency": "USD", "rate_microunits_per_hour": 2**63 - 1}
    result = recommend([machine(cost=cost)], Job(ram_mib=4096, minutes=minutes), NOW)
    assert len(str(result["candidates"][0]["cost"]["estimate_microunits"])) == digits
    advisor.record_decision(db, result)
    assert advisor.read_history(db)[0]["job"] == result["job"]


def test_decimal_ram_one_mib_short(tmp_path, capsys):
    path = tmp_path / "machines.json"
    path.write_text(advisor.MachineSet(machines=[machine(ram_available_mib=4577)]).model_dump_json())
    assert advisor.main(["--machines", str(path), "--now", NOW.isoformat(),
                         "--ram-decimal-gb", "4", "--minutes", "30", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["selected"] is None
    assert result["candidates"][0]["ram_spare_mib"] == -1
    assert result["candidates"][0]["reasons"] == ["ram_insufficient"]


def test_registry_is_not_history(tmp_path):
    from app.registry import import_snapshot

    db = tmp_path / "registry.sqlite"
    import_snapshot(db, Path("fixtures/resources.json"), now=NOW)
    before = db.read_bytes()
    with pytest.raises(ValueError):
        advisor.record_decision(db, recommend([machine()], JOB, NOW))
    assert db.read_bytes() == before


def test_history_read_missing(tmp_path):
    db = tmp_path / "missing.sqlite"
    assert advisor.main(["--show-history", "--history", str(db)]) == 2
    assert not db.exists()


@pytest.mark.parametrize("change", [
    {"unit_note": "private-marker"}, {"extra": "private-marker"},
    {"required_mib_with_headroom": 1}, {"minutes": True}, {"ram_bytes": 1234},
])
def test_corrupt_summary_fails_closed(tmp_path, capsys, change):
    db = tmp_path / "history.sqlite"
    result = recommend([machine()], JOB, NOW)
    result["job"].update(advisor.ram_details("--ram-gib", 4))
    result["job"].update(change)
    advisor.record_decision(db, result)
    before = db.read_bytes()
    assert advisor.main(["--show-history", "--history", str(db), "--json"]) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input_or_database"}
    assert db.read_bytes() == before


@pytest.mark.parametrize("field,value", [
    ("selected", "other"), ("decision", "no_candidate"), ("executed", True), ("mode", "other"),
])
def test_history_rejects_inconsistent_decision(tmp_path, field, value):
    db = tmp_path / "history.sqlite"
    result = recommend([machine()], JOB, NOW)
    advisor.record_decision(db, result)
    result[field] = value
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE decisions SET payload=?", (json.dumps(result),))
    with pytest.raises(ValueError):
        advisor.read_history(db)


def test_no_argument_echo(capsys):
    with pytest.raises(SystemExit) as exc:
        advisor.main(["--minutes", "private-marker"])
    assert exc.value.code == 2
    assert "private-marker" not in capsys.readouterr().err


def test_empty_now_does_not_use_wall_clock(tmp_path):
    db = tmp_path / "history.sqlite"
    assert advisor.main(["--machines", "fixtures/machines.json", "--now", "", "--history", str(db)]) == 2
    assert not db.exists()


def test_fixed_cost_missing_currency():
    result = recommend([machine(cost={"basis": "fixed_sunk"})], JOB, NOW)
    row = result["candidates"][0]
    assert result["decision"] == "no_candidate"
    assert row["reasons"] == ["cost_unknown"]
    assert row["cost"]["currency"] is None
    assert row["cost"]["estimate_microunits"] is None


@pytest.mark.parametrize("ranking", [[], ["other"], ["m1", "m1"], ["m1", "other"]])
def test_history_rejects_conflicting_ranking(tmp_path, ranking):
    db = tmp_path / "history.sqlite"
    result = recommend([machine(), machine(id="other", access="deny")], JOB, NOW)
    result["ranking"] = ranking
    advisor.record_decision(db, result)
    with pytest.raises(ValueError):
        advisor.read_history(db)
