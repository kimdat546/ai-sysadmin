import hashlib
import json

import pytest

from evaluations.refs_review import compare, unique_refs


@pytest.mark.parametrize("verdicts", [
    [False, True, True, True], [True, False, False, True], [False, True, False, False],
    [False, True, 0, True], [False, True],
])
def test_no_unique_nonempty_proof(verdicts):
    with pytest.raises(ValueError):
        unique_refs(2, verdicts)


def test_nonmonotone():
    assert unique_refs(3, [False, False, True, False, False, False, False, True]) == [2]


def test_review():
    lock = "ab" * 32
    questions = {str(i): dict(facts=["A", "B"]) for i in range(12)}
    result = dict(decision="yes", value=1, sufficient=[False, False, True, True])
    reviews = dict.fromkeys(questions, result)
    labels = dict.fromkeys(questions, dict(decision="yes", value=1, refs=[2], executed=False))

    def seal():
        raw = json.dumps(dict(lock=lock, reviews=reviews)).encode()
        return raw, hashlib.sha256(raw).hexdigest()

    raw, digest = seal()
    assert compare(raw, digest, lock, questions, lambda: labels)
    labels["0"] = labels["0"] | dict(refs=[1])
    assert not compare(raw, digest, lock, questions, lambda: labels)
    with pytest.raises(ValueError):
        compare(raw + b" ", digest, lock, questions, pytest.fail)
    with pytest.raises(ValueError):
        compare(raw, digest, "cd" * 32, questions, pytest.fail)
    reviews["11"] = result | dict(sufficient=[False, True, True, True])
    with pytest.raises(ValueError):
        compare(*seal(), lock, questions, pytest.fail)
    del reviews["11"]
    with pytest.raises(ValueError):
        compare(*seal(), lock, questions, pytest.fail)
