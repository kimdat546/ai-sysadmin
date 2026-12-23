"""Paired public controls. No inference, live adapter or paid route."""
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
from unittest.mock import Mock

import pytest

from app import consult, drill
from app.retrieval import retrieve
from evaluations import cloud_consult, cloud_smoke, pilot

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluations"
LABELS = json.loads((EVAL / "consult-default.json").read_bytes())
CLOCK = "2026-12-20T06:00:00Z"


def cases():
    for group in ("original", "variants", "additional"):
        for index, (question, label, *stamp) in enumerate(LABELS[group], 1):
            now = stamp[0] if stamp else LABELS["as_of"]
            yield pytest.param(group, index, question, label, now, id=f"{group}-{index}")


@pytest.fixture(scope="module")
def previous():
    # Public projection from previous_sha256, without runtime logs or smoke data.
    raw = (EVAL / "consult-control.jsonl").read_bytes()
    assert sha256(raw).hexdigest() == "4b10e2603f9162139c2fea0267a03090046ab1533bac16b34a86daf1e259b6fc"
    records = [json.loads(line) for line in raw.splitlines()]
    questions = {"original": [(q, cloud_consult.NOW) for q in pilot.QUESTIONS],
                 "variants": list(cloud_consult.VARIANTS)}
    expected = [(group, i) for group in questions for i in range(1, 7)]
    assert [(r["group"], r["index"]) for r in records] == expected
    result = {}
    for row in records:
        group, index = row["group"], row["index"]
        q, now = questions[group][index - 1]
        if row["called"]:
            _, frame = retrieve(q, now)
            prompt = cloud_consult.chat(frame, cloud_consult.SYSTEM)
            assert row["frame_sha256"] == sha256(prompt.encode()).hexdigest()
        else:
            assert row["frame_sha256"] is None
        result[group, index] = (q, now, row)
    return result


@pytest.fixture
def no_spend(monkeypatch):
    # Also catch attempted side effects that an application fallback might swallow.
    forbidden = Mock(side_effect=AssertionError("unexpected external call or ledger use"))
    for module, method in (
        (pilot, "run"), (cloud_smoke, "run"), (cloud_consult, "generate"),
        (drill, "execute"), (drill, "route_for"), (drill, "ledger_usage"),
        (sqlite3, "connect"), (subprocess, "Popen"), (os, "system"),
        (socket.socket, "connect"), (socket.socket, "sendto"),
    ):
        monkeypatch.setattr(module, method, forbidden)
    yield
    forbidden.assert_not_called()


@pytest.mark.parametrize("group,index,question,label,now", tuple(cases()))
def test_default_and_control(group, index, question, label, now, previous, no_spend,
                             monkeypatch, capsys):
    result = consult.consult(question, now)
    assert result.called is False and result.raw is None
    quote = LABELS["quotes"].get(label)
    text, ref, observed = quote or ("Thiếu căn cứ", None, None)
    expected = dict(kind="quote" if quote else "abstain", text=text,
                    reason="no_responder" if quote else label,
                    as_of=datetime.fromisoformat(now).isoformat(),
                    id=label if quote else None, source_ref=ref, observed_at=observed)
    assert asdict(result.final) == expected

    # Exercise argument routing as well as the default Python signature.
    direct = consult.consult
    spy = Mock(wraps=direct)
    monkeypatch.setattr(consult, "consult", spy)
    assert consult.main([question, "--now", now]) == 0
    spy.assert_called_once_with(question, now)
    assert json.loads(capsys.readouterr().out) == expected

    if group == "additional":
        raw = "synthetic invalid response"
    else:
        q, stamp, row = previous[group, index]
        assert (question, now) == (q, stamp)
        assert row["called"] is bool(quote)
        assert (row["kind"], row["final"], row["source"], row["observed"]) == (
            expected["kind"], text, ref, observed)
        assert row["reason"] == ("unverified" if quote else label)
        raw = row["raw"]
        assert (raw is not None) == bool(quote)

    responder = Mock(return_value=raw)
    control = direct(question, now, responder)
    assert control.called is bool(quote)
    if quote:
        responder.assert_called_once_with(retrieve(question, now)[1])
        assert control.raw == raw
    else:
        responder.assert_not_called()
        assert control.raw is None
    assert asdict(control.final) == dict(expected, reason="unverified" if quote else label)


def cli(*args, code=0):
    p = subprocess.run([sys.executable, "-B", "-m", "app.consult", *args],
                       cwd=ROOT, capture_output=True, text=True, timeout=12)
    assert p.returncode == code
    if not p.stdout:
        assert code == 2 and p.stderr
        return None
    assert not p.stderr
    return json.loads(p.stdout)


@pytest.mark.parametrize("group,index,question,label,now", tuple(cases()))
def test_real_runbook_cli(group, index, question, label, now):
    assert cli(question, "--now", now) == asdict(consult.consult(question, now).final)


def test_real_cli_invalid():
    assert cli("Bàn giao ca", code=2) is None
    bad = cli("Bàn giao ca", "--now", "not-a-timestamp")
    assert bad == dict(kind="abstain", text="Thiếu căn cứ", reason="invalid_input_or_fixture",
                       as_of=None, id=None, source_ref=None, observed_at=None)


def test_real_rules_cli(tmp_path):
    question = "Tôi cần 4 GB RAM trong 30 phút, nên chọn máy nào?"
    sources = ["--now", CLOCK, "--fixture", "fixtures/dashboard.json"]
    limits = "fixtures/capacity-limits.json"
    args = [*sources, "--evidence", limits]
    decision = cli(question, *args, "--finance", "fixtures/capacity-finance.json")
    assert decision["selected"] == "lab" and decision["decision"] == "recommend"
    assert decision["job"]["required_mib_with_headroom"] == 4578
    assert decision["candidates"][0]["quota_minutes"] == 30
    assert not decision["billing_verified"]
    waiting = cli(question, *args)
    assert waiting["selected"] is None and waiting["decision"] == "queue"
    assert waiting["candidates"][0]["estimate_microunits"] is None

    data = json.loads((ROOT / limits).read_bytes())
    data["limits"][0]["oom_last_15m"] = 1
    evidence = tmp_path / "oom.json"
    evidence.write_text(json.dumps(data))
    incident = cli("Máy nào đang có sự cố?", *sources, "--evidence", str(evidence))
    machine, = incident["machines"]
    finding, = machine["incidents"]
    assert machine["id"] == "lab" and finding["code"] == "oom"
    assert finding["evidence"][0]["source_ref"] == "demo-rules"
    assert "decision" not in incident
    for reply in (decision, waiting, incident):
        assert reply["kind"] == "rules"
        assert reply["executed"] is reply["execution_enabled"] is reply["model_called"] is False
    blocked = cli("Kiểm tra sự cố và restart", *args, code=2)
    assert blocked["reason"] == "unsupported_question"
    assert blocked["model_called"] is blocked["executed"] is False
