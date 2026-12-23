import json
from decimal import Decimal
from pathlib import Path

import pytest

from app import machine_capacity as mc
from app import placement_priority as pp


NOW = 1_800_000_000
SAMPLE = Path(__file__).resolve().parents[1] / "fixtures/machine-capacity-v1.example.json"
BASE = dict(kind="repo-job", repo="public", sensitive=False, internal_network=False,
            ram_mb=4000, minutes=30)


@pytest.fixture
def report():
    data = json.loads(SAMPLE.read_bytes())
    for row, gib in zip(data["machines"], (8, 7, 6), strict=True):
        row["latest"]["ram_available_bytes"] = gib * 2**30
    return mc.parse(json.dumps(data))


def answer(report, *, now=NOW, **updates):
    out = pp.choose(pp.Work(**(BASE | updates)), report, now=now)
    assert not out["execution_authorized"] and not out["reserved"]
    assert all(s["status"] in {"suitable", "unsuitable", "unknown"} and s["reason"] for s in out["sites"])
    assert "execution_authorized: false" in pp.render(out)
    return out


def site(out, key):
    return next(row for row in out["sites"] if row["site"] == key)


def test_public_repo_job_and_order(report):
    out = answer(report)
    assert out["recommendation"] == pp.DOCKER and out["fallback"] == pp.GH
    assert site(out, pp.GH)["status"] == "suitable"
    assert [s["site"] for s in out["sites"]] == [pp.CF, pp.DOCKER, pp.GH, "vps", "mac", "thinkpad-e480"]
    assert pp.render(out).startswith("Đề xuất có điều kiện: Docker Sandbox cloud.")
    assert answer(report, docker_credit_usd=Decimal(0))["recommendation"] == pp.GH
    assert set(out["local_machine_rental"]["machine_ids"]) == {"vps", "mac", "thinkpad-e480"}


def test_private_quota_unknown_or_exhausted(report):
    out = answer(report, repo="private", docker_credit_usd=Decimal(0))
    assert out["recommendation"] == pp.GH and out["fallback"] == "vps"
    assert site(out, pp.GH)["conditional"] and out["quota"]["actions_private_compute"] == "unknown"
    assert pp.render(out).startswith("Đề xuất có điều kiện: GitHub Actions.")
    assert answer(report, repo="private", private_compute_exhausted=True, docker_credit_usd=Decimal(0))["recommendation"] == "vps"


@pytest.mark.parametrize("gate", ["sensitive", "internal_network"])
@pytest.mark.parametrize("kind", ["repo-job", "http"])
def test_clouds_skipped_for_private_inputs(report, kind, gate):
    out = answer(report, kind=kind, **{gate: True})
    assert out["recommendation"] == "vps"
    assert all(site(out, k)["status"] == "unsuitable" for k in (pp.CF, pp.DOCKER, pp.GH))


LIGHT = dict(kind="http", repo="none", ram_mb=128, worker_cpu_ms=10, requests_per_day=100_000)


@pytest.mark.parametrize("kind", ["http", "cron"])
def test_light_work_at_limits(report, kind):
    out = answer(report, **(LIGHT | {"kind": kind, "minutes": 15}))
    assert out["recommendation"] == pp.CF and site(out, pp.CF)["conditional"] and out["fallback"] == "vps"
    assert out["quota"]["workers_daily_requests"] == "unknown"


@pytest.mark.parametrize("over", [
    {"ram_mb": 129}, {"worker_cpu_ms": 11}, {"requests_per_day": 100_001},
    {"workers_quota_exhausted": True}, {"kind": "cron", "minutes": 16},
])
def test_worker_limits_forbid_paid_upgrade(report, over):
    out = answer(report, **(LIGHT | over))
    assert out["recommendation"] == pp.DOCKER and site(out, pp.CF)["status"] == "unsuitable"


@pytest.mark.parametrize("field", ["worker_cpu_ms", "requests_per_day"])
def test_unmeasured_worker_not_suggested_as_conditional(report, field):
    out = answer(report, **(LIGHT | {field: None}))
    assert out["recommendation"] == pp.DOCKER
    assert site(out, pp.CF)["status"] == "unknown" and not site(out, pp.CF)["conditional"]


def test_no_site_and_stale_local_evidence(report):
    out = answer(report, kind="generic", ram_mb=500_000)
    assert out["recommendation"] is None and all(r["status"] == "unsuitable" for r in out["sites"])
    out = answer(report, kind="generic", now=NOW+421, docker_credit_usd=Decimal(0))
    assert out["recommendation"] is None and site(out, "vps")["status"] == "unknown"
    assert out["local_machine_rental"] is None
    assert site(answer(None), "vps")["status"] == "unknown"


def test_peer_order_uses_existing_rank_when_vps_excluded(report):
    packet = report.model_dump()
    packet["machines"][2]["latest"]["ram_available_bytes"] = 0
    out = answer(mc.parse(json.dumps(packet)), kind="generic", docker_credit_usd=Decimal(0))
    assert out["recommendation"] == "mac"  # current evidence gives Mac more headroom
    assert [s["site"] for s in out["sites"]][-2:] == ["mac", "thinkpad-e480"]
    packet["machines"][0]["latest"]["ram_available_bytes"] = 6 * 2**30
    assert answer(mc.parse(json.dumps(packet)), kind="generic", docker_credit_usd=Decimal(0))["recommendation"] == "thinkpad-e480"


@pytest.mark.parametrize("field", list(pp.FIELDS))
def test_missing_input_never_guessed(report, field):
    out = answer(report, **{field: None})
    assert out["scope"] == "missing_input" and out["recommendation"] is None
    assert pp.FIELDS[field] in pp.render(out)


def test_duration_limit_independent_from_machine_adviser(report):
    assert answer(report, minutes=60)["recommendation"] == pp.DOCKER
    out = answer(report, minutes=61)
    assert out["scope"] == "unsupported_duration" and out["recommendation"] is None
    assert mc.advise(report, "4 GB trong 61 phút", now=NOW)["requested_bytes"] == 4_000_000_000


@pytest.mark.parametrize(("visibility", "limit_gb", "last_mb", "fits_status"), [
    ("public", 16, 13_332, "suitable"), ("private", 8, 6_665, "unknown"),
])
def test_actions_with_headroom_at_last_fitting_mb(report, visibility, limit_gb, last_mb, fits_status):
    # Whole-MB CLI inputs, rounded up by capacity_job to whole MiB plus reserve.
    limit_bytes = limit_gb * 10**9
    for mb, expected in [(last_mb, fits_status), (last_mb + 1, "unsuitable")]:
        demand = mc.capacity_job(mb * 10**6, 30).required_mib * 2**20
        assert (demand <= limit_bytes) == (mb == last_mb)
        out = answer(report, repo=visibility, ram_mb=mb, docker_credit_usd=Decimal(0))
        assert site(out, pp.GH)["status"] == expected


@pytest.mark.parametrize(("visibility", "mb"), [("public", 16_000), ("private", 8_000)])
def test_cli_rejects_full_runner_ram_before_reserve(capsys, visibility, mb):
    assert pp.main(["--kind", "repo-job", "--repo", visibility, "--sensitive", "no",
                    "--internal-network", "no", "--ram-mb", str(mb), "--minutes", "30",
                    "--docker-credit-usd", "0"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["recommendation"] is None and site(out, pp.GH)["status"] == "unsuitable"
    assert not out["execution_authorized"]


def test_actions_requires_repo_job(report):
    assert site(answer(report, repo="none"), pp.GH)["status"] == "unsuitable"
    assert site(answer(report, kind="generic"), pp.GH)["status"] == "unsuitable"


def test_offline_cli_entry_point(capsys, tmp_path):
    args = ["--kind", "repo-job", "--repo", "private", "--sensitive", "no", "--internal-network",
            "no", "--ram-mb", "4000", "--minutes", "30", "--file", str(SAMPLE), "--replay-at", str(NOW)]
    assert pp.main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["recommendation"] == pp.DOCKER and result["fallback"] is None
    assert pp.main(args+["--text"]) == 0
    assert capsys.readouterr().out.strip() == pp.render(result)
    bad = tmp_path / "bad.json"
    bad.write_text('{"unexpected":"do not echo this"}')
    assert pp.main(["--file", str(bad)]) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input", "execution_authorized": False}

@pytest.mark.parametrize(("credit", "expected", "fallback"), [
    (None, pp.DOCKER, "vps"), (Decimal("0.14"), pp.DOCKER, None),
    (Decimal("0.139999"), "vps", None), (Decimal(0), "vps", None),
])
def test_generic_credit_budget(report, credit, expected, fallback):
    out = answer(report, kind="generic", repo="none", docker_credit_usd=credit)
    assert (out["recommendation"], out["fallback"]) == (expected, fallback)
    row = site(out, pp.DOCKER)
    assert row["estimate"] == {"size": "medium", "vcpus": 4, "ram_gib": 8, "seconds": 1800,
                               "required_bytes_with_headroom": 4578 * 2**20, "credit_usd": "0.14"}
    assert row["conditional"] == (credit is None)


def test_light_prefers_workers_to_docker_even_with_reported_credit(report):
    out = answer(report, **LIGHT, docker_credit_usd=Decimal("1"))
    assert (out["recommendation"], out["fallback"]) == (pp.CF, pp.DOCKER)
    assert site(out, pp.DOCKER)["billing_warning"] in pp.render(out)
    assert site(out, pp.DOCKER)["estimate"]["size"] == "micro"


def test_reserve_exceeds_largest_size_or_rounds_credit_up(report):
    assert site(answer(report, ram_mb=32_000), pp.DOCKER)["status"] == "unsuitable"
    out = answer(report, kind="generic", minutes=1, ram_mb=64, docker_credit_usd=Decimal("0.001166"))
    assert site(out, pp.DOCKER)["estimate"]["credit_usd"] == "0.001167"
    assert site(out, pp.DOCKER)["status"] == "unsuitable"


@pytest.mark.parametrize("credit", ["NaN", "-1", "Infinity", "bad"])
def test_cli_rejects_invalid_credit(credit, capsys):
    assert pp.main(["--docker-credit-usd", credit]) == 2
    assert not json.loads(capsys.readouterr().out)["execution_authorized"]

@pytest.mark.parametrize("credit", [None, Decimal("0.14")])
def test_docker_recommendation_warns_to_stop_even_with_enough_credit(report, credit):
    out = answer(report, kind="generic", docker_credit_usd=credit)
    assert out["recommendation"] == pp.DOCKER
    warning = site(out, pp.DOCKER)["billing_warning"]
    assert all(term in warning for term in ("hết credit", "vẫn chạy", "tính phí", "dừng sandbox"))
    assert warning in pp.render(out)
