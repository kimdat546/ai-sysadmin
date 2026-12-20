import json
from pathlib import Path

from app import monitor
from evaluations.incidents import cases, score


def test_frozen_public_cases():
    rows = list(cases())
    assert len({name for name, _, _ in rows}) == len(rows) == 31
    result = score(rows)
    assert result["errors"] == []
    assert result["tp"] == 35 and result["fp"] == result["fn"] == 0
    assert result["precision"] == result["recall"] == result["f1"] == 1


def test_metrics_count_each_label_even_on_partial_matches():
    result = score([("negative", set(), set()), ("partial", {"a", "b"}, {"a", "c"}),
                    ("miss", {"a"}, set())])
    assert result["errors"] == ["partial", "miss"] and result["exact"] == 1
    assert result["labels"]["a"] == dict(tp=1, fp=0, fn=1)
    assert (result["precision"], result["recall"], result["f1"]) == (0.5, 1/3, 0.4)
    assert score([("negative", set(), set())])["recall"] is None


def test_monitor_independent_expiry_and_no_raw_memory(tmp_path):
    batch = json.loads(Path("fixtures/monitor.json").read_bytes())
    batch["memory"] = [dict(meta=dict(batch["memory"][0]["meta"], id="demo-c"),
                            meminfo="MemTotal: 1048576 kB\nMemAvailable: 524287 kB\nprivate-marker")]
    path = tmp_path / "snapshot"
    path.write_text(json.dumps(batch))
    text = monitor.report(path, now="2026-12-19T06:00:00Z")
    assert "[critical/offline]" in text and "[warning/memory]" in text
    assert "ram_available_mib=511 (< 512 MiB, demo-memory)" in text
    assert "private-marker" not in text and "MemTotal" not in text
    later = monitor.report(path, now="2026-12-19T06:14:00Z")
    assert "[unknown/stale]" in later and "[warning/memory]" not in later
    assert "ram_available_mib=511" not in later
