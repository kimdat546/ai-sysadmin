"""Public synthetic benchmark only. No user inputs, live path, history or model."""
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from app import advisor, capacity

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def score(pairs):
    actual, expected, hits = Counter(), Counter(), Counter()
    errors = []
    count = 0
    for name, gold, predicted in pairs:
        count += 1
        if gold != predicted:
            errors.append(name)
        actual.update(predicted)
        expected.update(gold)
        hits.update(gold & predicted)
    tp = hits.total()
    fp = actual.total() - tp
    fn = expected.total() - tp
    return dict(dataset="public-synthetic", cases=count, exact=count - len(errors), errors=errors,
                tp=tp, fp=fp, fn=fn, precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / (tp + fn) if tp + fn else None,
                f1=2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
                labels={k: dict(tp=hits[k], fp=actual[k]-hits[k], fn=expected[k]-hits[k])
                        for k in sorted(actual.keys() | expected.keys())})


def cases():
    rows = json.loads((FIXTURES / "incidents.json").read_bytes())
    sample, = json.loads((FIXTURES / "dashboard.json").read_bytes())
    limits, = json.loads((FIXTURES / "capacity-limits.json").read_bytes())["limits"]
    local = FIXTURES.parent / ".local"
    local.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=local) as tmp:
        args = SimpleNamespace(fixture=Path(tmp)/"machines", evidence=Path(tmp)/"limits",
                               finance=FIXTURES / "capacity-finance.json", live_ardia=None,
                               snapshot=None, cpu=1, disk_mib=512, privacy="private")
        for row in rows:
            args.now = row.get("now", "2026-12-20T06:00:00Z")
            args.fixture.write_text(json.dumps([sample | row.get("sample", {})]))
            args.evidence.write_text(json.dumps({"limits": [limits | row.get("limits", {})]}))
            result = capacity.assess(args, advisor.ram_details("--ram-decimal-gb", 4), 30)
            candidate, = result["candidates"]
            predicted = {label for item in candidate["incidents"]
                         for label in item.get("signals", [item["code"]])}
            if predicted and (candidate["eligible"] or result["decision"] != "queue"):
                raise ValueError("incident failed to block scheduling")
            yield row["id"], set(row["labels"]), predicted


if __name__ == "__main__":
    print(json.dumps(score(cases()), indent=2))
