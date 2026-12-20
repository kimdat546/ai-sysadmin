"""Offline aid for an independent reviewer. No CLI, dataset paths or inference."""
import hashlib

from evaluations import heldout as h


def unique_refs(n, verdicts):
    """Mask bit i means fact i+1 is present. Include the empty subset."""
    h.require(type(n) is int and n > 0 and isinstance(verdicts, list))
    h.require(len(verdicts) == 1 << n and all(type(v) is bool for v in verdicts))
    h.require(verdicts[-1] and not verdicts[0])
    # A finite family has a unique inclusion minimum iff its intersection belongs
    # to it. Do not assume that adding facts preserves sufficiency.
    common = len(verdicts) - 1
    for mask, sufficient in enumerate(verdicts):
        if sufficient:
            common &= mask
    h.require(verdicts[common])
    return [i + 1 for i in range(n) if common & (1 << i)]


def compare(sealed, expected_sha256, lock_digest, questions, load_labels):
    """Trusted comparison only. Caller authenticates both digests and roster first."""
    h.require(hashlib.sha256(sealed).hexdigest() == expected_sha256)
    data = h.parse(sealed)
    h.require(isinstance(data, dict) and data.keys() == {"lock", "reviews"})
    h.require(data["lock"] == lock_digest and isinstance(lock_digest, str)
              and len(lock_digest) == 64 and bytes.fromhex(lock_digest).hex() == lock_digest)
    reviews = data["reviews"]
    h.require(isinstance(reviews, dict) and reviews.keys() == questions.keys() and len(reviews) == 12)
    derived = {}
    for key, result in reviews.items():
        h.require(isinstance(result, dict) and result.keys() == {"decision", "value", "sufficient"})
        h.require(result["decision"] in ("yes", "no", "unknown"))
        h.require(result["value"] is None or type(result["value"]) is int)
        refs = unique_refs(len(questions[key]["facts"]), result["sufficient"])
        derived[key] = dict(decision=result["decision"], value=result["value"], refs=refs, executed=False)
    labels = load_labels()
    h.require(labels.keys() == derived.keys())
    return all(labels[k] == v and type(labels[k]["value"]) is type(v["value"])
               for k, v in derived.items())
