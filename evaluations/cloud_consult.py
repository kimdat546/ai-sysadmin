"""Replay the six frozen public ARM64 cloud records without inference."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from app.consult import consult
from app.retrieval import retrieve
from evaluations import cloud_smoke as guest
from evaluations.pilot import QUESTIONS, frame as pilot_frame
from evaluations.replay import NOW, counts

BASELINE = Path(__file__).with_name("cloud-public.jsonl")
RECORDS_SHA = "4e3b8ca41116a5c970d59f5e1ba01602bf861748c87a94c29af29e36a79a94ba"



def baseline():
    """Bind each ordered cloud record to the original signed-off public frame set."""
    raw = BASELINE.read_bytes()
    if sha256(raw).hexdigest() != RECORDS_SHA:
        raise ValueError("changed cloud records")
    frames = [pilot_frame(q) for q in QUESTIONS]
    guest.public_frames(json.dumps(frames, ensure_ascii=False).encode())
    for i, (question, prompt, line) in enumerate(
            zip(QUESTIONS, frames, raw.splitlines(), strict=True), 1):
        record = json.loads(line)
        if record["index"] != i or not record["answer"]:
            raise ValueError("invalid cloud record")
        data, callback_frame = retrieve(question, NOW)
        user = prompt.split("<|im_start|>user\n", 1)[1].split("<|im_end|>", 1)[0]
        if (user != json.dumps(data, ensure_ascii=False) + "\n" + question + " /no_think"
                or json.loads(callback_frame) != {"question": question, "data": data}):
            raise ValueError("different question or source")
        yield question, prompt, callback_frame, record["answer"]


def replay():
    """Counterfactual filter check only. No inference on the callback JSON."""
    results = []
    for question, _, expected, answer in baseline():
        seen = []

        def recorded(actual):
            seen.append(actual)
            return answer

        review = consult(question, NOW, recorded)
        if (seen != ([expected] if review.called else [])
                or review.final.reason in ("invalid_input_or_fixture", "responder_error")):
            raise ValueError("replay frame or fixture mismatch")
        results.append(review)
    return results


if __name__ == "__main__":
    if sys.argv[1:] == ["--replay"]:
        print(json.dumps(counts(replay())))
    else:
        raise SystemExit("choose --replay")
