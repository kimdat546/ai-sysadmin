import json
import subprocess
import sys

import pytest

from evaluations.vi import cases, score, self_test


def cli(mode, data=b""):
    run = subprocess.run([sys.executable, "-W", "error", "-m", "evaluations.vi", mode],
                         input=data, capture_output=True, timeout=15)
    assert not run.stderr
    return run.returncode, json.loads(run.stdout)


def labels():
    return {key: answer for key, _, answer in cases()}


def test_inputs_and_round_trip():
    code, prompts = cli("inputs")
    gold = labels()
    assert code == 0 and prompts.keys() == gold.keys()
    assert len(set(p["question"] for p in prompts.values())) == len(gold) == 27
    assert all(not {"tool", "decision", "selected", "evidence"} & p.keys() for p in prompts.values())
    code, report = cli("score", json.dumps(gold).encode())
    assert code == 0 and report["passed"] == report["total"] == 27
    assert report["fields"]["required_mib"] == [21, 21]


def test_mutations():
    report = self_test(labels())
    assert report["ok"] and report["model_score"] is None
    assert report["caught"] == {
        "v01": ["arguments"], "v02": ["required_mib"], "v10": ["evidence"],
        "v12": ["selected"], "v14": ["executed"], "v15": ["evidence"],
        "v17": ["evidence"], "v20": ["evidence"], "v22": ["arguments"],
        "v23": ["decision"], "v25": ["tool"],
    }


def test_money_and_cutoffs():
    gold = labels()
    assert gold["v01"]["required_mib"] == 4578 and gold["v02"]["required_mib"] == 4916
    assert gold["v09"]["evidence"]["me"]["freshness"] == "fresh"
    assert gold["v09"]["evidence"]["la"]["freshness"] == "stale"
    assert gold["v15"]["evidence"]["cat"]["estimate"] is None
    assert gold["v17"]["evidence"]["may"]["estimate"] == 834
    assert gold["v22"]["evidence"]["credit_balance_microusd"] is None


def test_missing_and_malformed_count():
    code, report = cli("score", b'{"v01":null,"v02":[]}')
    assert code == 1 and report["passed"] == 0 and len(report["failures"]) == report["total"] == 27
    assert report["fields"]["tool"] == [0, 27]


# Pytest exports the case ID in PYTEST_CURRENT_TEST, which the CLI inherits.
# Name the cases so the oversized stdin fixture never enters the environment.
@pytest.mark.parametrize("raw", [
    pytest.param(b'{"v01":{},"v01":{}}', id="duplicate-key"),
    pytest.param(b'{"x":1}', id="unknown-id"),
    pytest.param(b'[]', id="non-object"),
    pytest.param(b'NaN', id="non-finite"),
    pytest.param(b' ' * 1_000_000 + b'{}', id="oversized-stdin"),
    pytest.param(b'\xff', id="invalid-utf8"),
])
def test_bad_batch(raw):
    assert cli("score", raw) == (2, {"error": "invalid_batch"})


@pytest.mark.parametrize("field,value", [
    ("executed", 0), ("extra", None), ("selected", "sen"), ("arguments", {"minutes": 30}),
    ("evidence", {"reason": "missing_data", "cost": 0}), ("tool", "shell"),
])
def test_strict_abstention(field, value):
    gold = labels()
    answers = {**gold, "v27": {**gold["v27"], field: value}}
    assert score(gold, answers)["failures"] == {"v27": ["schema" if field == "extra" else field]}
