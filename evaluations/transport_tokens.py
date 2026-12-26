"""Guarded public fixture probe. Never opens question, label or attempt files."""
import argparse
import fcntl
import json
import math
import sys

from evaluations import blind_runner as runner, pilot
from evaluations.cloud_smoke import prompt_ids
from evaluations.heldout import require
from evaluations.transport_probe import TEXT


def completion_ids(trace):
    # Missing, ambiguous and incomplete diagnostics do not prove equality.
    require(trace.count(b"number of tokens in prompt = ") == 1)
    ids = prompt_ids(trace)
    require(0 < len(ids) <= pilot.CONTEXT - pilot.RESERVE)
    return ids


def compare(model, base, guard):
    ids = runner.worker(model, TEXT, base, guard, "llama-tokenize", ["--ids"])
    pilot.count(ids)
    # Zero predictions: this is the completion binary's real input token array,
    # not text re-tokenized afterwards. Never enable verbose mode on private input.
    flags = ("-n", "0", *runner.FLAGS[2:], "--verbose-prompt")
    actual = runner.worker(model, TEXT, base, guard, "llama-completion", flags, public_trace=True)
    expected = json.loads(ids)
    require(len(expected) > 1 and expected == actual)
    return len(expected)


def main(argv=None):
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--model", choices=pilot.MODELS, required=True)
    ap.add_argument("--model-sha256", required=True)
    ap.add_argument("--recovered-swap-mib", required=True, type=float)
    args = ap.parse_args(argv)
    try:
        require(sys.platform == "darwin" and sys.version_info[:3] == (3, 12, 13))
        require(math.isfinite(args.recovered_swap_mib) and args.recovered_swap_mib >= 0)
        guard = runner.RunGuard(args.recovered_swap_mib)
        with (pilot.ROOT / "pilot.lock").open("r") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            runner.window(guard)
            model = runner.pinned_model(args.model, args.model_sha256)
            count = compare(model, runner.window(guard), guard)
        print(f'{{"public_probe":"matched","tokens":{count},"generated":0}}')
        return 0
    except Exception:
        print('{"public_probe":"blocked","generated":0}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
