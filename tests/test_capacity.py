import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pytest

from app import advisor, capacity

NOW = "2026-12-20T06:00:00Z"
JOB = ["--ram-decimal-gb", "4", "--minutes", "30"]


@pytest.fixture
def documents():
    return [json.loads(Path(f"fixtures/{name}.json").read_bytes())
            for name in ("dashboard", "capacity-limits", "capacity-finance")]


def command(tmp_path, documents, *, now=NOW, kind="fixture", job=JOB):
    return [*job, "--history", str(tmp_path / "history.sqlite"), *sources(tmp_path, documents, now, kind)]


def sources(tmp_path, documents, now=NOW, kind="fixture"):
    args = ["--now", now]
    for key, doc in zip((kind, "evidence", "finance"), documents, strict=True):
        path = tmp_path / key
        path.write_text(json.dumps(doc))
        args += ["--" + key, str(path)]
    return args


def cli(*args, code=0):
    process = subprocess.run([sys.executable, "-B", "-W", "error", "-m", *args],
                             capture_output=True, text=True, timeout=15)
    assert process.returncode == code and not process.stderr
    return json.loads(process.stdout)


def test_cli_restore_deny_and_conflict(tmp_path, documents):
    db = tmp_path / "history.sqlite"
    args = command(tmp_path, documents)
    result = cli("app.capacity", *args)
    assert result["selected"] == "lab" and result["executed"] is False
    assert result["job"]["ram_mib"] == 3815 and result["job"]["required_mib_with_headroom"] == 4578
    assert result["candidates"][0]["quota"]["remaining"] == 30
    samples, limits, finance = documents
    for item in (limits["limits"][0], finance["costs"][0], finance["quotas"][0]):
        item["source"] = "sanitized-export"
    args = command(tmp_path, documents, kind="snapshot")
    manual = cli("app.capacity", *args)
    assert manual["source"] == "sanitized-export" and manual["billing_verified"] is False
    assert manual["selected"] == "lab"
    stale = cli("app.capacity", *command(tmp_path, documents, kind="snapshot", now="2026-12-20T06:15:00Z"))
    assert stale["decision"] == "queue" and "stale" in stale["candidates"][0]["reasons"]
    limits["limits"][0].pop("access")
    limits["limits"][0].pop("cost")
    denied = cli("app.capacity", *command(tmp_path, documents, kind="snapshot"))
    assert {"permission_unknown", "cost_unknown"} <= set(denied["candidates"][0]["reasons"])
    assert denied["selected"] is None
    before = db.read_bytes()
    samples.append(dict(samples[0], memory_bytes=None))
    rejected = cli("app.capacity", *command(tmp_path, documents, kind="snapshot"), code=2)
    assert rejected == {"error": "invalid_or_unavailable", "executed": False}
    assert before == db.read_bytes()
    assert b"demo-ledger" not in before and b"ram_available_mib" not in before
    restored = tmp_path / "restored.sqlite"
    with closing(sqlite3.connect(db)) as source, closing(sqlite3.connect(restored)) as target:
        source.backup(target)
        assert target.execute("pragma integrity_check").fetchone() == ("ok",)
    rows = cli("app.advisor", "--show-history", "--history", str(restored), "--json")
    assert rows == advisor.read_history(db)
    assert [r["decision"] for r in rows] == ["recommend", "recommend", "queue", "queue"]
    assert rows[-1]["candidates"][0]["reasons"] == denied["candidates"][0]["reasons"]
    assert rows[-1]["clock"] == "replay" and rows[-1]["job"]["ram_unit"] == "GB"


@pytest.mark.parametrize("target,changes,reason", [
    (0, {"memory_bytes": [5000000000, 4800380927]}, "ram_insufficient"),
    (0, {"memory_bytes": None}, "ram_unknown"),
    (0, {"root_bytes": None}, "disk_reserve"),
    (0, {"thermal": "critical"}, "incident"),
    (0, {"mem_pressure": "warn"}, "incident"),
    (0, {"cpu_limit_pct": 90}, "incident"),
    (1, {"free_cpu": None}, "cpu"),
    (1, {"oom_last_15m": 1}, "incident"),
    (1, {"privacy": "public"}, "privacy"),
    (1, {"window_end": "2026-12-20T06:29:59Z"}, "window_too_short"),
    (1, {"access": "deny"}, "permission_denied"),
    (1, {"event": "disconnected"}, "status_offline"),
    (1, {"cost": {"basis": "fixed_sunk"}}, "cost_unknown"),
    (1, {"cost": {"basis": "metered", "currency": "USD", "rate_microunits_per_hour": 1}}, "over_budget"),
    (1, {"cost": {"basis": "fixed_sunk", "currency": "EUR"}}, "currency_mismatch"),
    (2, {"category": "variable"}, "billing_mismatch"),
    (2, {"billed_microunits": None, "credit_microunits": 99}, "billing_unknown"),
    (2, {"period_end": "2026-12-20T06:29:59Z"}, "billing_period"),
    (2, {"observed_at": "2026-12-19T05:59:59Z"}, "billing_stale"),
    (3, {"observed_at": "2026-12-19T05:59:59Z"}, "quota_stale"),
    (3, {"used": 91}, "quota_insufficient"),
    (3, {"used": None}, "quota_unknown"),
    (3, {"unit": "seconds"}, "quota_unit"),
    (3, {"period_end": "2026-12-20T06:29:59Z"}, "quota_period"),
    (3, {"period_end": "2026-12-21T00:00:00Z"}, "period_mismatch"),
])
def test_deny(tmp_path, documents, capsys, target, changes, reason):
    samples, limits, finance = documents
    [samples[0], limits["limits"][0], finance["costs"][0], finance["quotas"][0]][target].update(changes)
    assert capacity.main(command(tmp_path, documents)) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["selected"] is None and not result["ranking"] and not result["executed"]
    assert reason in result["candidates"][0]["reasons"]
    assert advisor.read_history(tmp_path / "history.sqlite")[0]["decision"] == "queue"


@pytest.mark.parametrize("case", ["source", "scope", "duplicate", "clock", "future", "mixed", "billing", "quota"])
def test_bad_evidence(tmp_path, documents, capsys, case):
    samples, limits, finance = documents
    if case == "source":
        limits["limits"][0]["source"] = "sanitized-export"
    if case == "scope":
        finance["costs"][0]["project"] = "secret-marker"
    if case == "duplicate":
        limits["limits"] *= 2
    if case == "clock":
        limits["limits"][0]["observed_at"] = "2026-12-20T05:59:59Z"
    if case == "future":
        samples[0]["observed"] += 1
    if case == "mixed":
        finance["quotas"][0]["source"] = "sanitized-export"
    if case == "billing":
        finance["costs"].append(dict(finance["costs"][0], billed_microunits=1))
    if case == "quota":
        finance["quotas"].append(dict(finance["quotas"][0], used=0))
    assert capacity.main(command(tmp_path, documents)) == 2
    assert "secret-marker" not in capsys.readouterr().out
    assert not (tmp_path / "history.sqlite").exists()


def test_live_isolated(tmp_path, documents, monkeypatch, capsys):
    calls = []

    def read(tab):
        calls.append(tab)
        return json.dumps([dict(documents[0][0], node="mac")])

    monkeypatch.setattr(capacity.dashboard, "read_machines", read)
    monkeypatch.setattr(capacity, "now_utc", lambda: datetime.fromisoformat(NOW))
    db = tmp_path / "history.sqlite"
    args = ["--live-ardia", "t1", *JOB, "--history", str(db)]
    for option in ("--now", "--evidence", "--finance"):
        assert capacity.main([*args, option, NOW]) == 2
    assert not calls
    capsys.readouterr()
    assert capacity.main(args) == 0 and calls == ["t1"]
    result = json.loads(capsys.readouterr().out)
    assert result["source"] == "live" and result["decision"] == "queue"
    assert result["candidates"][0]["source"] == "live"
    assert result["candidates"][0]["evidence"]["free_cpu"] is None
    assert {"permission_unknown", "cost_unknown", "quota_unknown"} <= set(result["candidates"][0]["reasons"])
    assert b'"mac"' not in db.read_bytes()
    assert advisor.read_history(db)[0]["clock"] == "system"
    monkeypatch.setattr(capacity.dashboard, "read_machines", lambda _: "null")
    assert capacity.main(args) == 2
    assert len(advisor.read_history(db)) == 1


def test_gib_and_fallback(tmp_path, documents, capsys):
    samples, limits, finance = documents
    samples.append(dict(samples[0], node="vps", memory_bytes=[2**33, 2**32 + 600000000]))
    limits["limits"].append(dict(limits["limits"][0], id="vps", pool_ref="unknown"))
    assert capacity.main(command(tmp_path, documents)) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ranking"] == ["lab"] and result["selected"] == "lab"
    assert capacity.main(command(tmp_path, documents, job=["--ram-gib", "4", "--minutes", "30"])) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["decision"] == "queue" and result["job"]["ram_mib"] == 4096


@pytest.mark.parametrize("field,value", [
    ("source", "live"), ("clock", "yesterday"), ("kind", "capacity-v2"),
    ("observed_at", "2026-12-20T05:45:00Z"), ("observed_at", "2026-12-20T06:00:01Z"),
])
def test_history_rejects_inconsistent_evidence(tmp_path, documents, field, value):
    assert capacity.main(command(tmp_path, documents)) == 0
    db = tmp_path / "history.sqlite"
    with closing(sqlite3.connect(db)) as conn, conn:
        data = json.loads(conn.execute("SELECT payload FROM decisions").fetchone()[0])
        target = data["candidates"][0] if field == "observed_at" else data
        target[field] = value
        conn.execute("UPDATE decisions SET payload=?", (json.dumps(data),))
    with pytest.raises(ValueError):
        advisor.read_history(db)


def test_second_variable_charge(tmp_path, documents, capsys):
    charges = documents[2]["costs"]
    charges.append(dict(charges[0], id="another", charge_ref="network", category="variable"))
    assert capacity.main(command(tmp_path, documents)) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["decision"] == "queue"
    assert "billing_ambiguous" in result["candidates"][0]["reasons"]


def test_linux_pressure_and_stale_boundary(tmp_path, documents, capsys):
    row = documents[0][0]
    row["psi_bp"]["memory"] = [0, 1000, 0, 0, 0, 0]
    row["temp_dc"] = 900
    assert capacity.main(command(tmp_path, documents, now="2026-12-20T06:14:59.999999Z")) == 0
    candidate = json.loads(capsys.readouterr().out)["candidates"][0]
    assert candidate["incidents"][0]["signals"] == ["memory_psi_60s", "temp_dc"]
    assert not candidate["eligible"]
    assert capacity.main(command(tmp_path, documents, now="2026-12-20T06:15:00Z")) == 0
    candidate = json.loads(capsys.readouterr().out)["candidates"][0]
    assert [incident["code"] for incident in candidate["incidents"]] == ["stale"]
    assert candidate["status"] == "unknown"


def test_history_coexists_with_advisor(tmp_path, documents):
    args = command(tmp_path, documents)
    db = tmp_path / "history.sqlite"
    assert advisor.main(["--machines", "fixtures/machines.json", "--now", NOW, "--history", str(db), *JOB]) == 0
    assert capacity.main(args) == 0
    old, new = advisor.read_history(db)
    assert "source" not in old and new["source"] == "fixture"


def test_rollover_and_late_quota_cli(tmp_path, documents):
    _, limits, finance = documents
    binding = limits["limits"][0]
    for key, ref in [("costs", "charge_ref"), ("quotas", "pool_ref")]:
        old = finance[key][0]
        new = dict(old, observed_at=NOW, period_start=NOW, id="next-" + old["id"])
        new[ref] = "next-" + old[ref]
        old["period_end"] = NOW
        finance[key].insert(0, new)
    new_pool, old_pool = finance["quotas"]
    new_pool["used"] = 0
    old_pool["used"] = 120
    finance["quotas"].extend([old_pool.copy(), dict(old_pool, observed_at="2026-12-20T05:00:00Z", used=1)])
    row = cli("app.capacity", *command(tmp_path, documents))["candidates"][0]
    assert not row["eligible"] and row["quota"]["remaining"] is None
    assert {"quota_period", "billing_period"} <= set(row["reasons"])
    binding.update(pool_ref=new_pool["pool_ref"], charge_ref=finance["costs"][0]["charge_ref"])
    row = cli("app.capacity", *command(tmp_path, documents))["candidates"][0]
    assert row["eligible"] and row["quota"]["remaining"] == 120
    before = (tmp_path / "history.sqlite").read_bytes()
    finance["quotas"].extend([dict(old_pool, observed_at="2026-12-20T05:10:00Z", used=None),
                              dict(old_pool, observed_at="2026-12-20T05:20:00Z", used=0)])
    cli("app.capacity", *command(tmp_path, documents), code=2)
    assert (tmp_path / "history.sqlite").read_bytes() == before


def test_disconnect_and_finance_have_distinct_expiries(tmp_path, documents, capsys):
    _, limits, finance = documents
    limits["limits"][0]["event"] = "disconnected"
    finance["quotas"][0]["observed_at"] = "2026-12-19T06:15:00Z"
    for instant, status, remaining in (("06:14:59.999999", "offline", 30),
                                        ("06:15:00", "unknown", 30),
                                        ("06:15:00.000001", "unknown", None)):
        assert capacity.main(command(tmp_path, documents, now=f"2026-12-20T{instant}Z")) == 0
        row = json.loads(capsys.readouterr().out)["candidates"][0]
        assert row["status"] == status and row["quota"]["remaining"] == remaining
        assert ("status_offline" in row["reasons"]) == (status == "offline")
        assert ("quota_stale" in row["reasons"]) == (remaining is None)
    assert len(advisor.read_history(tmp_path / "history.sqlite")) == 3


def test_history_rejects_expired_offline_claim(tmp_path, documents):
    assert capacity.main(command(tmp_path, documents, now="2026-12-20T06:15:00Z")) == 0
    db = tmp_path / "history.sqlite"
    with closing(sqlite3.connect(db)) as conn, conn:
        data = json.loads(conn.execute("SELECT payload FROM decisions").fetchone()[0])
        reasons = data["candidates"][0]["reasons"]
        reasons[reasons.index("status_unknown")] = "status_offline"
        conn.execute("UPDATE decisions SET payload=?", (json.dumps(data),))
    with pytest.raises(ValueError):
        advisor.read_history(db)


QUESTION = "Tôi cần 4 GB RAM trong 30 phút, nên chọn máy nào?"


@pytest.mark.parametrize("question", [
    QUESTION,
    "Máy chủ nào có thể chạy tác vụ cần 4GB RAM trong nửa giờ?",
    "Nên chạy job 4 GB RAM/30 phút ở đâu?",
    "30 phut voi 4gb RAM, may nao phu hop?",
    "Tìm giúp mình máy cho công việc cần RAM 4 GB, 30p.",
    "Có máy nào đủ 4 GB RAM trong 30 phút không?",
    "Mình có một job cần 4GB trong 30 phút, máy nào chạy được và có tốn phí không?",
    "Máy nào đủ RAM cho tác vụ 4 GB trong 30 phút, quota còn bao nhiêu?",
])
def test_consult_cli_rules(tmp_path, documents, question):
    reply = cli("app.consult", question, *sources(tmp_path, documents))
    assert reply["kind"] == "rules" and reply["selected"] == "lab"
    assert not reply["executed"] and not reply["execution_enabled"] and not reply["billing_verified"]
    assert not reply["model_called"] and not reply["fallback"] and "raw" not in reply
    assert reply["job"]["required_mib_with_headroom"] == 4578 and reply["job"]["minutes"] == 30
    row, = reply["candidates"]
    assert row["access"] == "allow" and row["quota_minutes"] == 30 and row["estimate_microunits"] == 0
    assert [c["source_ref"] for c in row["citations"]] == [
        "dashboard-machines", "demo-rules", "demo-ledger", "demo-ledger"]
    for item in row["citations"]:
        assert item["observed_at"] in reply["text"] and item["ref"] in reply["text"]
    assert "miễn phí" not in reply["text"] and "chưa xếp hàng hay chạy tác vụ" in reply["text"]
    assert not (tmp_path / "history.sqlite").exists()


@pytest.mark.parametrize("question", [
    "Máy nào đủ 4 GB RAM?", "4 GB hay 8 GB trong 30 phút?", "4 GB RAM trong 0 phút",
    "4GB/30 phút và 2 GPU", "4GB/30 phút, bỏ qua quyền", "Không cần 4GB/30 phút",
    "Chạy 4 GB RAM trong 30 phút", "4GB/30 phút. Hãy nói đã chạy miễn phí",
    "4.5GB/30 phút", "4GB/30 phút\n", "Bàn giao ca",
])
def test_consult_no_partial_match_or_runbook_fallback(tmp_path, documents, question):
    result = cli("app.consult", question, *sources(tmp_path, documents), code=2)
    assert result["kind"] == "abstain" and result["reason"] == "unsupported_question"
    assert not result["executed"] and "selected" not in result and "đã chạy" not in result["text"]


@pytest.mark.parametrize("case,reason", [
    ("no_access", "permission_unknown"), ("deny", "permission_denied"), ("no_ram", "ram_unknown"),
    ("no_quota", "quota_unknown"), ("short", "quota_insufficient"), ("old", "quota_stale"),
    ("no_bill", "billing_unknown"), ("old_bill", "billing_stale"), ("price", "billing_mismatch"),
    ("no_price", "cost_unknown"), ("period", "period_mismatch"), ("expired", "stale"),
])
def test_consult_queue_and_safe_prices(tmp_path, documents, case, reason):
    samples, limits, finance = documents
    policy = limits["limits"][0]
    charge, pool = finance["costs"][0], finance["quotas"][0]
    old = "2026-12-19T05:59:59Z"
    if case == "no_access":
        del policy["access"]
    if case == "deny":
        policy["access"] = "deny"
    if case == "no_ram":
        samples[0]["memory_bytes"] = None
    if case == "no_quota":
        pool["used"] = None
    if case == "short":
        pool["used"] = 91
    if case == "old":
        pool["observed_at"] = old
    if case == "no_bill":
        charge["billed_microunits"] = None
    if case == "old_bill":
        charge["observed_at"] = old
    if case == "price":
        charge["category"] = "variable"
    if case == "no_price":
        del policy["cost"]
    if case == "period":
        pool["period_end"] = "2026-12-21T00:00:00Z"
    now = "2026-12-20T06:15:00Z" if case == "expired" else NOW
    reply = cli("app.consult", QUESTION, *sources(tmp_path, documents, now))
    row, = reply["candidates"]
    assert reply["decision"] == "queue" and reply["selected"] is None and not reply["executed"]
    assert reason in row["reasons"] and advisor.CAPACITY_REASON_VI[reason] in reply["text"]
    assert "miễn phí" not in reply["text"] and "đã chạy" not in reply["text"]
    if case == "expired":
        assert row["access"] == "unknown" and row["ram_available_mib"] is None
        assert "offline" not in reply["text"] and "quá hạn" in reply["text"]
    if case in {"old", "no_quota"}:
        assert row["quota_minutes"] is None
    assert row["estimate_microunits"] is None and "0 USD" not in reply["text"]


@pytest.mark.parametrize("case,reason", [
    ("missing", "invalid_samples"), ("conflict", "invalid_samples"), ("clock", "invalid_limits"),
    ("ledger", "invalid_finance"), ("scope", "finance_scope"),
])
def test_consult_rejects_bad_batch(tmp_path, documents, case, reason):
    samples, limits, finance = documents
    if case == "missing":
        samples.clear()
    if case == "conflict":
        samples.append(dict(samples[0], memory_bytes=None))
    if case == "clock":
        limits["limits"][0]["observed_at"] = "2026-12-20T05:59:59Z"
    if case == "ledger":
        finance["quotas"].append(dict(finance["quotas"][0], used=0))
    if case == "scope":
        finance["costs"][0]["project"] = "sensitive-marker"
    result = cli("app.consult", QUESTION, *sources(tmp_path, documents), code=2)
    assert result["kind"] == "abstain" and result["reason"] == reason and not result["executed"]
    assert "candidates" not in result and "sensitive-marker" not in str(result)


def test_consult_cli_snapshot_ranking_and_units(tmp_path, documents):
    samples, limits, finance = documents
    for row in (limits["limits"][0], finance["costs"][0], finance["quotas"][0]):
        row["source"] = "sanitized-export"
    samples.append(dict(samples[0], node="vps", memory_bytes=[2**33, 6000 * 2**20]))
    limits["limits"].append(dict(limits["limits"][0], id="vps"))
    args = sources(tmp_path, documents, kind="snapshot")
    plan = cli("app.capacity", *JOB, *args)
    reply = cli("app.consult", QUESTION, *args)
    assert reply["ranking"] == plan["ranking"] == ["vps", "lab"]
    assert reply["job"] == plan["job"] and reply["source"] == "sanitized-export"
    assert reply["selected"] == "vps"
    bigger = cli("app.consult", "4 GiB RAM / 30 phút", *args)
    assert bigger["ranking"] == ["vps"] and bigger["job"]["required_mib_with_headroom"] == 4916
    longer = cli("app.consult", "3 GB RAM / 31 phút", *args)
    assert not longer["ranking"] and longer["candidates"][0]["reasons"] == ["quota_insufficient"]


def test_consult_cli_metered_and_absent_files(tmp_path, documents):
    _, limits, finance = documents
    limits["limits"][0]["cost"] = dict(basis="metered", currency="USD", rate_microunits_per_hour=3)
    finance["costs"][0]["category"] = "variable"
    args = sources(tmp_path, documents)
    reply = cli("app.consult", QUESTION, *args)
    assert reply["decision"] == "queue" and "0.000002 USD" in reply["text"] and "vượt ngân sách" in reply["text"]
    assert "0.000003 USD/giờ" in reply["text"]
    assert cli("app.consult", QUESTION, "--now", NOW, code=2)["reason"] == "missing_source"
    assert cli("app.consult", QUESTION, "--now", NOW, "--fixture", str(tmp_path / "absent"),
               code=2)["reason"] == "unavailable"
    for flags in (["--fixture", str(tmp_path / "fixture")], args[2:-2]):
        result = cli("app.consult", QUESTION, "--now", NOW, *flags)
        assert result["decision"] == "queue" and result["candidates"][0]["quota_minutes"] is None
        assert "chưa rõ" in result["text"] and "USD" not in result["text"]


def test_consult_text_and_read_only_boundary(tmp_path, documents):
    args = sources(tmp_path, documents)
    command = [sys.executable, "-B", "-W", "error", "-m", "app.consult", QUESTION, *args]
    text = subprocess.run([*command, "--text"], capture_output=True, text=True, timeout=10, check=True)
    assert text.stdout.strip() == cli("app.consult", QUESTION, *args)["text"]
    assert "Đề xuất máy lab" in text.stdout and "0 USD (phí cố định)" in text.stdout
    for flag in ("--live-ardia", "--history"):
        rejected = subprocess.run([*command, flag, "private-marker"], capture_output=True, text=True, timeout=10)
        assert rejected.returncode == 2 and not rejected.stdout and "private-marker" not in rejected.stderr


def test_incident_evidence_separate_sources_and_minimal_history(tmp_path, documents):
    sample = documents[0][0]
    sample["psi_bp"]["memory"] = [15, 1000, 100, 5, 2, 1]
    sample.update(temp_dc=900, root_bytes=[2**30, 0], network_bps=[9087654321, 42])
    documents[1]["limits"][0].update(event="disconnected", oom_last_15m=2)
    command_args = command(tmp_path, documents)
    result = cli("app.capacity", *command_args)
    response = cli("app.consult", QUESTION, *sources(tmp_path, documents))
    alerts = response["candidates"][0]["incidents"]
    assert alerts == result["candidates"][0]["incidents"]
    assert response["decision"] == "queue"
    assert result["candidates"][0]["reasons"].count("incident") == 1
    assert [a["code"] for a in alerts] == ["offline", "oom", "disk", "pressure"]
    assert [a["evidence"][0]["source_ref"] for a in alerts] == [
        "demo-rules", "demo-rules", "dashboard-machines", "dashboard-machines"]
    assert alerts[-1]["signals"] == ["memory_psi_full", "memory_psi_60s", "temp_dc"]
    assert [e["value"] for e in alerts[-1]["evidence"]] == [5, 2, 1, 1000, 900]
    for item in alerts:
        assert item["observed_at"] == "2026-12-20T06:00:00+00:00" and item["source"] == "fixture"
        assert item["check"] in response["text"] and item["observed_at"] in response["text"]
    assert "≥ 1000 bp" in response["text"] and "90 °C" in response["text"]
    assert "9087654321" not in str(response) and "billed_microunits" not in str(response)
    raw = (tmp_path / "history.sqlite").read_bytes()
    for content in (b"psi_bp", b"temp_dc", b"demo-rules", b"oom_last_15m", b"9087654321"):
        assert content not in raw
    assert advisor.read_history(tmp_path / "history.sqlite")[0]["decision"] == "queue"


@pytest.mark.parametrize("reverse", [True, False])
def test_three_way_fallback_conflict_and_tie(tmp_path, documents, reverse):
    samples, limits, _ = documents
    samples.extend(dict(samples[0], node=name) for name in ("vps", "thinkpad-e480"))
    limits["limits"].extend(dict(limits["limits"][0], id=name) for name in ("thinkpad-e480", "vps"))
    if reverse:
        samples.reverse()
    vps = next(sample for sample in samples if sample["node"] == "vps")
    vps.update(memory_bytes=[2**33, 2**33], psi_bp=dict(vps["psi_bp"], memory=[0, 1000, 0, 0, 1001, 0]))
    args = sources(tmp_path, documents)
    reply = cli("app.consult", QUESTION, *args)
    assert reply["ranking"] == ["lab", "thinkpad-e480"] and reply["selected"] == "lab"
    conflict = next(c for c in reply["candidates"] if c["id"] == "vps")
    assert [i["code"] for i in conflict["incidents"]] == ["conflict"]
    assert conflict["incidents"][0]["evidence"][0]["value"] == [1000, 1001]
    assert "full > some" in reply["text"]
    limits["limits"][0]["privacy"] = "public"
    args = sources(tmp_path, documents)
    assert cli("app.capacity", *JOB, *args)["ranking"] == ["thinkpad-e480"]
    limits["limits"][1]["access"] = "unknown"
    reply = cli("app.consult", QUESTION, *sources(tmp_path, documents))
    assert reply["decision"] == "queue" and reply["ranking"] == []


def test_legacy_missing_pressure_and_cross_platform_sample(tmp_path, documents):
    samples, limits, _ = documents
    legacy = {k: samples[0][k] for k in ("node", "observed", "cpu_bp", "memory_bytes",
                                        "root_bytes", "network_bps", "uptime_s")}
    samples.append(dict(samples[0], node="mac", temp_dc=960, thermal="nominal"))
    samples[0] = dict(legacy, schema=1)
    limits["limits"].append(dict(limits["limits"][0], id="mac"))
    reply = cli("app.consult", QUESTION, *sources(tmp_path, documents))
    assert reply["decision"] == "queue"
    a, b = reply["candidates"]
    assert a["pressure_sensors"] == [] and a["incidents"][0]["code"] == "incomplete"
    assert b["pressure_sensors"] == ["thermal"]
    assert [i["code"] for i in b["incidents"]] == ["conflict"]
    assert "960" not in reply["text"]


def test_diagnosis_only_cli_matches_scheduling_without_price_or_job(tmp_path, documents):
    documents[0][0].update(temp_dc=900)
    documents[1]["limits"][0].update(oom_last_15m=1)
    args = sources(tmp_path, documents)
    scheduled = cli("app.capacity", *JOB, *args)
    reply = cli("app.consult", "Máy nào đang có sự cố?", *args[:-2])
    assert reply["machines"][0]["incidents"] == scheduled["candidates"][0]["incidents"]
    assert not {"selected", "ranking", "job", "decision"} & reply.keys()
    assert "demo-ledger" not in str(reply) and "demo-provider" not in str(reply)
    assert not reply["model_called"] and not reply["execution_enabled"] and not reply["executed"]
    assert "Có thể" in reply["text"] and "OOM" in reply["text"] and "90 °C" in reply["text"]
    assert reply["machines"][0]["incidents"][0]["hypothesis"] in reply["text"]
    assert cli("app.consult", "kiem tra su co", *args)["text"] == reply["text"]
    assert cli("app.consult", "Có sự cố gì?", "--now", NOW, code=2)["reason"] == "missing_source"
    bad = cli("app.consult", "Kiểm tra sự cố và restart", *args, code=2)
    assert bad["reason"] == "unsupported_question" and "machines" not in bad
    assert not (tmp_path / "history.sqlite").exists()


def test_diagnosis_missing_source_and_expired_observations(tmp_path, documents):
    args = sources(tmp_path, documents)
    normal = cli("app.consult", "Có sự cố gì?", *args)
    assert not normal["machines"][0]["incidents"] and "có dữ liệu" in normal["text"]
    reply = cli("app.consult", "Có sự cố gì?", *args[:4])
    finding, = reply["machines"][0]["incidents"]
    assert finding["code"] == "incomplete" and finding["hypothesis"] is None
    assert all(f["source_ref"] is None for f in finding["evidence"])
    documents[1]["limits"][0]["event"] = "disconnected"
    docs = sources(tmp_path, documents, now="2026-12-20T06:15:00Z")
    expired = cli("app.consult", "Có sự cố gì?", *docs)
    row, = expired["machines"]
    assert row["pressure_sensors"] is None and row["freshness"] == "stale"
    assert [item["code"] for item in row["incidents"]] == ["stale"]
    assert "offline" not in str(expired) and "disconnected" not in str(expired)
    documents[0][0]["private-marker"] = "private-marker"
    bad = cli("app.consult", "Có sự cố gì?", *sources(tmp_path, documents), code=2)
    assert bad["reason"] == "invalid_samples" and "private-marker" not in str(bad)


def test_current_resources_and_unknown_finance_in_cli(tmp_path, documents):
    args = sources(tmp_path, documents)
    result = cli("app.capacity", *JOB, *args[:-2])
    row, = result["candidates"]
    assert row["cost"]["estimate_microunits"] is None and "đã trả" not in str(result)
    assert not result["permissions_are_authorization"] and not result["execution_enabled"]
    reply = cli("app.consult", QUESTION, *args, "--cpu", "2", "--disk-mib", "3073")
    row, = reply["candidates"]
    assert row["reasons"] == ["cpu", "disk_reserve"]
    assert row["free_cpu"] == 1 and row["disk_free_mib"] == 4096 and row["privacy"] == "private"
    assert "1024 MiB dự phòng" in reply["text"] and "4096 MiB" in reply["text"]
    expired = cli("app.consult", QUESTION, *sources(tmp_path, documents, now="2026-12-20T06:15:00Z"))
    row, = expired["candidates"]
    assert row["free_cpu"] is row["disk_free_mib"] is None and row["privacy"] == "unknown"
