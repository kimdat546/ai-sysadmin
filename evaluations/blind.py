"""Offline preflight only. Never print data, labels, predictions or exceptions."""
import json
import re

from evaluations import heldout as h


def frame(prompt):
    return ("<|im_start|>user\n" + h.model_input(prompt)
            + " /no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")


def check(questions, families):
    # Check all identifiers, including those belonging to other records.
    metadata = set(questions) | set(families.values())
    for prompt in questions.values():
        text = h.normalized(json.dumps(prompt, ensure_ascii=False))
        h.require(not any(tag in text for tag in metadata))
        h.require(not re.search(r'<\||\|>|/think|/no_think|\b(?:decision|executed|refs|labels?|answers?)\b', text))
        h.require(frame(prompt).count("<|im_start|>") == 2)
    return len(questions)


def main():
    try:
        questions, families, _ = h.load(h.ROOT)
        total = check(questions, families)
        h.require(total == 12)
    except Exception:
        print('{"preflight":"blocked"}')
        return 2
    print(json.dumps(dict(preflight="ok", total=total, predictions=0, score=None)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
