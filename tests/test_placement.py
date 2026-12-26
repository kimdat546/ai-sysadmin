import json
from pathlib import Path

import pytest

from app.placement import Request, schedule

DATA = Path("fixtures/placement.json").read_text()
NOW = "2026-12-20T05:14:59.999999Z"


def plan(**changes):
    data = json.loads(DATA)
    data["nodes"][0].update(changes)
    return schedule(Request.model_validate_json(json.dumps(data)), NOW)


@pytest.mark.parametrize("change,label", [
    ({}, None), ({"oom_last_15m": 1}, "oom"), ({"disk_free_mib": 1}, "disk"),
    ({"ram_available_mib": 511}, "memory"), ({"status": "offline"}, "offline"),
    ({"free_cpu": None}, "incomplete"), ({"oom_last_15m": None}, "incomplete"),
    ({"observed_at": "2026-12-20T04:59:59Z", "status": "offline"}, "stale"),
    ({"observed_at": "2026-12-20T05:15:01Z"}, "future"),
])
def test_labeled_cases(change, label):
    result = plan(**change)
    alerts = result["candidates"][0]["incidents"]
    assert [a["code"] for a in alerts] == ([label] if label else [])
    assert all(a["check"] and a["severity"] for a in alerts)
    assert result["decision"] == ("queue" if label else "recommend")
    assert not result["executed"]


@pytest.mark.parametrize("change", [
    {"privacy": "public"}, {"privacy": "unknown"}, {"free_cpu": 0},
    {"disk_free_mib": 1535}, {"access": "unknown"}, {"window_minutes": None},
    {"cost": {"basis": "unknown"}},
    {"cost": {"basis": "metered", "currency": "USD", "rate_microunits_per_hour": 1}},
])
def test_deny(change):
    result = plan(**change)
    assert result["selected"] is None and result["ranking"] == []


def test_fallback_and_duplicates():
    data = json.loads(DATA)
    data["nodes"].append(dict(data["nodes"][0]))
    with pytest.raises(ValueError):
        Request.model_validate_json(json.dumps(data))
    data["nodes"][1]["id"] = "demo-b"
    data["nodes"][0]["privacy"] = "public"
    assert schedule(Request.model_validate_json(json.dumps(data)), NOW)["ranking"] == ["demo-b"]


@pytest.mark.parametrize("status", ["online", "offline"])
def test_expired_status_is_only_historical_evidence(status):
    data = json.loads(DATA)
    data["nodes"][0]["status"] = status
    request = Request.model_validate_json(json.dumps(data))
    for stamp in ("05:15:00", "05:15:00.000001"):
        result = schedule(request, f"2026-12-20T{stamp}Z")
        row = result["candidates"][0]
        assert result["decision"] == "queue" and row["freshness"] == "stale"
        assert row["status"] == "unknown" and row["evidence"]["status"] == status
        assert "status_offline" not in row["reasons"] and "stale" in row["reasons"]
        assert [item["code"] for item in row["incidents"]] == ["stale"]


def test_direct_triage_and_stricter_job_age():
    from app.placement import triage

    data = json.loads(DATA)
    data["job"]["max_age_seconds"] = 60
    request = Request.model_validate_json(json.dumps(data))
    for flag in (False, True):
        incidents = triage(request.nodes[0], "2026-12-20T05:15:00Z", dashboard=flag)
        assert [i["code"] for i in incidents] == ["stale"]
        result = schedule(request, NOW, dashboard=flag)
        assert result["telemetry_ttl_seconds"] == 900
        assert result["candidates"][0]["incidents"] == incidents
        assert result["decision"] == "queue"


@pytest.mark.parametrize("time,code", [
    ("2026-12-20T05:15:00Z", "stale"), ("2026-12-20T04:59:59Z", "future"),
])
def test_noncurrent_snapshot_has_no_effective_grants_or_price(time, code):
    result = schedule(Request.model_validate_json(DATA), time)
    row, = result["candidates"]
    assert row["access"] == row["status"] == "unknown"
    assert row["cost"]["estimate_microunits"] is row["ram_available_mib"] is row["window_minutes"] is None
    assert row["evidence"]["access"] == "allow" and row["evidence"]["ram_available_mib"] == 4096
    assert [item["code"] for item in row["incidents"]] == [code]
    assert {"cost_unknown", "permission_unknown", "ram_unknown", "window_unknown"} <= set(row["reasons"])
    assert not result["permissions_are_authorization"] and not result["execution_enabled"]


def test_no_mixing_synthetic_and_manual_candidates():
    data = json.loads(DATA)
    data["nodes"].append(dict(data["nodes"][0], id="manual", source="sanitized-export"))
    with pytest.raises(ValueError):
        Request.model_validate_json(json.dumps(data))


@pytest.mark.parametrize("time", [1797746400, "2026-12-20T05:00:00.0000001Z"])
def test_placement_uses_same_strict_utc_as_evidence(time):
    with pytest.raises(ValueError):
        plan(observed_at=time)


def test_reserve_boundary_is_not_an_incident():
    for disk, expected in ((1535, ["disk_reserve"]), (1536, [])):
        row, = plan(disk_free_mib=disk)["candidates"]
        assert row["reasons"] == expected and not row["incidents"]
