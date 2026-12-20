import json
from hashlib import sha256

import pytest

from evaluations.manifest import audit


def sample():
    return [dict(case_id=name, split=name, family="group-" + name, domain="synthetic",
                 source_ref="demo", license_ref="demo-license", rights_review="demo-rights",
                 label_review="demo-label", verification="test",
                 observed_at=f"2026-01-0{i}T00:00:00Z",
                 input_sha256=sha256(name.encode()).hexdigest(),
                 label_sha256=sha256(b"demo").hexdigest())
            for i, name in enumerate(("train", "dev", "test"), 1)]


def check(rows):
    rights = {("demo", "demo-license", r["input_sha256"], "demo-rights") for r in sample()}
    labels = {(r["input_sha256"], r["label_sha256"], "test", "demo-label") for r in sample()}
    return audit(json.dumps(dict(version="demo", cases=rows)), rights=rights, labels=labels)


def test_metadata_only():
    result = check(sample())
    assert result == check(sample()) and not result["training_authorized"]
    assert result["counts"] == dict(train=1, dev=1, test=1)


@pytest.mark.parametrize("field", ["case_id", "family", "input_sha256", "observed_at", "split"])
def test_overlap(field):
    rows = sample()
    rows[-1][field] = rows[0][field]
    with pytest.raises(ValueError):
        check(rows)


@pytest.mark.parametrize("field", ["source_ref", "license_ref", "rights_review", "label_review",
                                   "verification", "label_sha256", "prompt"])
def test_missing_evidence(field):
    rows = sample()
    rows[0][field] = "a" * 64
    with pytest.raises(ValueError):
        check(rows)


def test_registry_never_promotes():
    from evaluations.manifest import Candidate, compare

    manifest = check(sample())
    card = Candidate(version="trial", rollback_version="rules", dataset_digest=manifest["digest"],
                     artifact_digest="a"*64, code_commit="b"*40, hardware_ref="demo",
                     parameters_ref="demo", evaluation_ref="demo", baseline_correct=0,
                     candidate_correct=1, evaluated=1)
    options = dict(manifest=manifest, current_version="rules", artifact_sha256="a"*64)
    result = compare(card, **options)
    assert result["decision"] == "review" and result["active"] == "rules" and not result["promoted"]
    assert compare(card.model_copy(update={"baseline_correct": 1}), **options)["decision"] == "retain"
    for change in ({"evaluated": 2}, {"rollback_version": "old"}, {"candidate_correct": 2},
                   {"dataset_digest": "b"*64}, {"artifact_digest": "b"*64}):
        with pytest.raises(ValueError):
            compare(card.model_copy(update=change), **options)
