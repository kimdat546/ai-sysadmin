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
    args = [*job, "--now", now, "--history", str(tmp_path / "history.sqlite")]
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
