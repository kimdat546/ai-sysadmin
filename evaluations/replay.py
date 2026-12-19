"""Replay public E480 records through the application, without inference."""
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from app.consult import consult
from evaluations.pilot import QUESTIONS, frame

NOW = "2026-12-19T12:00:00Z"


def replay():
    records = Path(__file__).with_name("e480-public.jsonl").read_bytes()
    if sha256(records).hexdigest() != "8b41633c6ae659b82e3116420e4b6ca29e40edfa3c31739039ecbb5ed9f6f1ee":
        raise ValueError("changed E480 records")
    prompts = json.dumps([frame(q) for q in QUESTIONS], ensure_ascii=False).encode()
    if sha256(prompts).hexdigest() != "34d4e8a529a4301843bf6462a02b5e7c4e768e7ef7ecbdee351b10278c6f3833":
        raise ValueError("pilot frames changed")

    results = []
    for index, (question, row) in enumerate(zip(QUESTIONS, records.splitlines(), strict=True), 1):
        record = json.loads(row)
        if record["index"] != index:
            raise ValueError("unexpected pilot order")
        answer = record["answer"].removesuffix(" [end of text]")
        results.append(consult(question, NOW, lambda _, answer=answer: answer))
    return results


def counts(results):
    kinds = Counter(r.final.kind for r in results)
    return dict(skipped=sum(not r.called for r in results),
                quotes=kinds["quote"], verified=kinds["model"], abstained=kinds["abstain"])


if __name__ == "__main__":
    print(json.dumps(counts(replay())))
