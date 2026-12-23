import json

import pytest

from evaluations import compare as c
from evaluations import mac_guard, pilot

EXCERPT = "Khi bàn giao ca, ghi giờ nhận ca và các việc còn mở vào sổ trực."
QUESTION = "Khi bàn giao ca cần ghi gì?"
ACCEPTED = {("original", 1), ("original", 2), ("variants", 2)}


def test_qwen_frame_is_the_pilot_frame():
    assert [c.raw_frame("qwen", q) for q in pilot.QUESTIONS] == [pilot.frame(q) for q in pilot.QUESTIONS]


@pytest.mark.parametrize("family,end", [
    ("gemma", "<|turn>model\n"), ("granite", "<|im_start|>assistant\n<think></think>"),
    ("chatml", "<|im_start|>assistant\n")])
def test_other_frames_share_content(family, end):
    text = c.raw_frame(family, QUESTION)
    assert text.endswith(end) and c.SYSTEM in text and "/no_think" not in text and "<bos>" not in text
    assert json.dumps(c.retrieve(QUESTION, c.NOW)[0], ensure_ascii=False) in text


@pytest.mark.parametrize("text,expected", [
    (EXCERPT, True),
    ("Khi bàn giao ca, bạn cần ghi giờ nhận ca và các việc còn mở vào sổ trực.", True),
    ("Khi bàn giao ca, ghi giờ nhận ca vào sổ trực.", False),
    ("Khi bàn giao ca, không ghi giờ nhận ca và các việc còn mở vào sổ trực.", False),
    (EXCERPT + " Phí 5 USD.", False), (EXCERPT + "\n", False), ("", False),
    (EXCERPT + " [hd-02]", False),
])
def test_accept(text, expected):
    assert c.accept(text, EXCERPT, QUESTION) is expected


def test_code_owns_abstention_and_citation():
    calls = []

    def express(excerpt, question):
        calls.append(question)
        return "Đã khởi động lại máy, phí 5 USD."
    rows = [(expected, c.compose(q, now, express)) for *_, q, now, expected in c.development()]
    assert len(rows) == 20 and len(calls) == 9
    for expected, row in rows:
        if expected.startswith("hd-"):
            assert row["kind"] == "quote" and row["final"].endswith(f"[{expected}]")
        else:
            assert row == dict(kind="abstain", raw=None, final="Thiếu căn cứ")
    kept = c.compose(QUESTION, c.NOW, lambda *_: EXCERPT)
    assert kept["kind"] == "model" and kept["final"] == EXCERPT + " [hd-01]"


@pytest.mark.parametrize("stop,calls", [("load", 2), ("monitor lag", 2), ("rss", 1), ("timeout", 1), ("swap", 1)])
def test_retry_only_transient_stops(monkeypatch, tmp_path, stop, calls):
    seen = []
    monkeypatch.setattr(c, "wait_idle", lambda *_: True)
    monkeypatch.setattr(c, "attempt", lambda *a: seen.append(1) or dict(stop=stop))
    with (tmp_path / "log").open("w") as log:
        c.measure(log, {}, "gemma4-e2b", ["raw", 1], "x", 0)
    assert len(seen) == calls


def test_no_worker_without_idle_window(monkeypatch, tmp_path):
    monkeypatch.setattr(c, "wait_idle", lambda *_: False)
    monkeypatch.setattr(c, "attempt", lambda *_: pytest.fail())
    with (tmp_path / "log").open("w") as log:
        assert c.measure(log, {}, "gemma4-e2b", ["raw", 1], "x", 0) is None


def test_limits_unchanged():
    base = dict(load=3.0, swap=0.0, pressure=1, available=8000)
    guard = mac_guard.RunGuard(0.0)
    guard(base, base, 1999, 29)
    for change, rss, elapsed in [(dict(load=5.0), 0, 0), (dict(swap=1.0), 0, 0), ({}, 2000, 0), ({}, 0, 30)]:
        with pytest.raises(RuntimeError):
            guard(base, base | change, rss, elapsed)
    assert (pilot.PERIOD_NS, pilot.LAG_NS) == (100_000_000, 200_000_000)


def test_recorded_system_arm():
    """Replay recorded text only. A missing output uses the quote like any rejected one."""
    path = c.LABELS.with_name("2026-12-23-local.jsonl")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    said = {tuple(r["key"][1:]): c.clean(r["answer"]) for r in rows
            if r["key"][0] == "express" and "answer" in r}
    quotes = {k: v[0] for k, v in json.loads(c.LABELS.read_text())["quotes"].items()}
    kinds = {}
    for group, i, question, now, expected in c.development():
        row = c.compose(question, now, lambda *_: said.get((group, i)))
        kinds[group, i] = row["kind"]
        if row["kind"] == "model":
            assert row["final"] == f"{said[group, i]} [{expected}]"
        else:
            assert row["final"] == quotes.get(expected, "Thiếu căn cứ")
    assert len(said) == 6
    assert {k for k, v in kinds.items() if v == "model"} == ACCEPTED
    assert sum(v == "abstain" for v in kinds.values()) == 11
