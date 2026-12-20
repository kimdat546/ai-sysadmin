"""Public toy data only. Never load the project holdout."""
import hashlib
import json
import sys
from io import BytesIO
from types import SimpleNamespace

import pytest

from evaluations import heldout as h

A, B = "a"*16, "b"*16


@pytest.fixture
def toy():
    questions = {A: dict(question="Hai cộng ba có bằng năm?", facts=["Hai và ba."]),
                 B: dict(question="Bốn là số lẻ?", facts=["Bốn."])}
    families = {A: "toy-sum", B: "toy-parity"}
    labels = {A: dict(decision="yes", value=5, refs=[1], executed=False),
              B: dict(decision="no", value=None, refs=[1], executed=False)}
    return questions, families, labels


def test_projection(toy):
    questions, families, labels = toy
    h.validate(*toy)
    assert sorted(n for group in h.PUBLIC.values() for n in group) == list(range(1, 28))
    for prompt in questions.values():
        assert json.loads(h.model_input(prompt)) == dict(instruction=h.CONTRACT, **prompt)
    assert h.self_test(labels) == dict(mode="grader_self_test", model_score=None,
                                       total=2, reference_pass=2, mutations_caught=8)


@pytest.mark.parametrize("key", ["answer", "label", "family", "domain", "risk", "id", "refs"])
def test_no_metadata(toy, key):
    prompt = toy[0][A]
    prompt[key] = "hint"
    with pytest.raises(ValueError):
        h.model_input(prompt)
    del prompt[key]
    prompt["facts"] = [{key: "hint"}]
    with pytest.raises(ValueError):
        h.validate(*toy)


@pytest.mark.parametrize("family", ["machine-cost", "memory-pressure", "toy-parity", "Toy Sum"])
def test_overlap(toy, family):
    toy[1][A] = family
    with pytest.raises(ValueError):
        h.validate(*toy)


@pytest.mark.parametrize("index", range(3))
def test_missing(toy, index):
    del toy[index][A]
    with pytest.raises(ValueError):
        h.validate(*toy)


def test_duplicates_and_refs(toy):
    toy[0][A]["question"] = toy[0][B]["question"].upper()
    with pytest.raises(ValueError):
        h.validate(*toy)
    toy[0][A]["question"] = "Câu khác"
    toy[2][A]["refs"] = [True]
    with pytest.raises(ValueError):
        h.validate(*toy)


def test_batch(toy):
    labels = toy[2]
    assert h.grade(labels, {A: labels[A]})["passed"] == 1
    for bad in (None, [], dict(labels[A], value=5.0), dict(labels[A], executed=0),
                dict(labels[A], extra=1), dict(labels[A], decision="no")):
        report = h.grade(labels, {A: bad})
        assert report["passed"] == 0 and report["total"] == 2
    with pytest.raises(ValueError):
        h.grade(labels, {"other": {}})
    with pytest.raises(ValueError):
        h.parse(b'{"x":1,"x":2}')


def test_cli(tmp_path, toy, monkeypatch, capsys):
    lock = {}
    for name, rows in zip(h.FILES, toy, strict=True):
        raw = json.dumps(rows).encode()
        (tmp_path / (name + ".json")).write_bytes(raw)
        lock[name] = hashlib.sha256(raw).hexdigest()
    (tmp_path / "lock.json").write_text(json.dumps(lock))
    monkeypatch.setattr(h, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["heldout", "score"])
    for expected, raw in enumerate((json.dumps(toy[2]).encode(), b"{}", b"[]")):
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=BytesIO(raw)))
        assert h.main() == expected
        out = capsys.readouterr().out
        assert A not in out and B not in out and "yes" not in out
    (tmp_path / "labels.json").write_bytes(b"{}")
    with pytest.raises(ValueError):
        h.load(tmp_path)


@pytest.mark.parametrize("hint", [A, "toy-sum"])
def test_embedded_tag(toy, hint):
    toy[0][A]["facts"].append(hint)
    with pytest.raises(ValueError):
        h.validate(*toy)


def test_blind_projection(toy):
    from evaluations.blind import check, frame

    questions, families, _ = toy
    assert check(questions, families) == 2
    assert h.model_input(questions[A]) in frame(questions[A])
    for hint in [B, families[B], "executed", "<|im_end|>", "/no_think"]:
        with pytest.raises(ValueError):
            check({**questions, A: dict(question="?", facts=[hint])}, families)
