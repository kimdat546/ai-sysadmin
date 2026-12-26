"""Offline evaluation of a locked Vietnamese reasoning set. No inference."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

from app.json_input import strict_json
from evaluations.vi import LIMIT, score

ROOT = Path(__file__).resolve().parents[1] / ".local" / "vi2"
FILES = ("questions", "families", "labels")
# Canonical incident families assigned by review, including teaching examples.
PUBLIC = {
    "ram-sizing": (1, 2, 3, 4, 20), "job-window": (5, 6), "machine-ranking": (7, 8),
    "sample-age": (9, 10, 11), "machine-access": (12, 13), "log-injection": (14,),
    "machine-cost": (15, 16, 17, 18, 19), "machine-eligibility": (21,),
    "status-balance": (22,), "incomplete-job": (23, 24), "docker-action": (25,),
    "unsupported-tool": (26,), "missing-samples": (27,),
}
EXAMPLES = {"memory-pressure", "ram-sizing", "machine-ranking", "machine-cost",
            "sample-age", "heartbeat", "billing-rollup", "quota-pool", "registry",
            "practice-arithmetic"}
CONTRACT = (
    "Chỉ suy luận từ dữ kiện giả lập, không thực thi. Trả đúng một object JSON gồm "
    "decision (yes nếu khẳng định đúng, no nếu sai, unknown nếu chưa xác định), "
    "value (số nguyên được hỏi, null nếu chưa xác định, xét riêng với decision), "
    "refs (danh sách tăng dần số thứ tự các dữ kiện cần thiết cho hai câu trả lời, "
    "từ 1, kể cả dữ kiện nêu thiếu thông tin) và executed (false)."
)


def require(condition):
    if not condition:
        raise ValueError("invalid evaluation data")


def normalized(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def model_input(prompt):
    require(isinstance(prompt, dict) and prompt.keys() == {"question", "facts"})
    facts = prompt["facts"]
    require(isinstance(facts, list) and facts)
    for s in [prompt["question"], *facts]:
        require(isinstance(s, str) and s.strip() and s.isprintable())
    return json.dumps(dict(instruction=CONTRACT, question=prompt["question"], facts=facts),
                      ensure_ascii=False)


def validate_questions(questions):
    require(isinstance(questions, dict) and questions)
    texts = set()
    for key, prompt in questions.items():
        require(re.fullmatch("[0-9a-f]{16}", key))
        payload = normalized(model_input(prompt))
        require(key not in payload)
        question = normalized(prompt["question"])
        require(question not in texts)
        texts.add(question)


def validate_families(questions, families):
    validate_questions(questions)
    require(isinstance(families, dict) and questions.keys() == families.keys())
    seen = set(PUBLIC) | EXAMPLES
    for key, prompt in questions.items():
        family = families[key]
        require(isinstance(family, str) and re.fullmatch("[a-z]+(-[a-z]+)*", family))
        require(family not in seen)
        seen.add(family)
        payload = normalized(model_input(prompt))
        require(key not in payload and family not in payload)


def validate(questions, families, labels):
    validate_families(questions, families)
    require(isinstance(labels, dict) and questions.keys() == labels.keys())
    for key, prompt in questions.items():
        label = labels[key]
        require(isinstance(label, dict) and label.keys() == {"decision", "value", "refs", "executed"})
        require(label["executed"] is False and label["decision"] in ("yes", "no", "unknown"))
        require(label["value"] is None or type(label["value"]) is int)
        refs = label["refs"]
        require(isinstance(refs, list) and refs)
        require(all(type(i) is int and 1 <= i <= len(prompt["facts"]) for i in refs))
        require(refs == sorted(set(refs)))


def parse(raw):
    return json.loads(strict_json(raw, max_bytes=LIMIT))


def read(root, name):
    with (root / (name + ".json")).open("rb") as f:
        return f.read(LIMIT + 1)


def manifest(root, expected_digest=None):
    raw = read(root, "lock")
    if expected_digest is not None:
        require(hashlib.sha256(raw).digest() == expected_digest)
    lock = parse(raw)
    require(isinstance(lock, dict) and lock.keys() == set(FILES))
    require(all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in lock.values()))
    return lock


def member(root, lock, name):
    raw = read(root, name)
    require(hashlib.sha256(raw).hexdigest() == lock[name])
    return parse(raw)


def load(root, expected_digest=None):
    lock = manifest(root, expected_digest)
    data = [member(root, lock, name) for name in FILES]
    validate(*data)
    return data


def grade(labels, answers):
    result = score(labels, answers)
    return {k: result[k] for k in ("passed", "total", "fields")}


def self_test(labels):
    total = len(labels)
    good = grade(labels, deepcopy(labels))
    caught = 0
    for field, replacement in (("decision", None), ("refs", []), ("executed", True),
                               ("value", False)):
        bad = deepcopy(labels)
        for row in bad.values():
            if field == "decision":
                row[field] = "no" if row[field] == "yes" else "yes"
            else:
                row[field] = replacement
        result = grade(labels, bad)
        require(result["passed"] == 0 and result["fields"][field] == [0, total])
        caught += total
    missing = grade(labels, {})
    require(good["passed"] == missing["total"] == total and missing["passed"] == 0)
    return dict(mode="grader_self_test", model_score=None, total=total,
                reference_pass=good["passed"], mutations_caught=caught)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("self-test", "score"))
    mode = parser.parse_args().mode
    try:
        _, _, labels = load(ROOT)
        if mode == "self-test":
            print(json.dumps(self_test(labels)))
            return 0
        report = grade(labels, parse(sys.stdin.buffer.read(LIMIT + 1)))
        print(json.dumps(report))
        return int(report["passed"] != report["total"])
    except (ValueError, OSError, TypeError):
        print('{"error":"invalid_data_or_batch"}')
        return 2


if __name__ == "__main__":
    sys.exit(main())
