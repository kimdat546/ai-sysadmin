"""Public replay and independent synthetic responses only."""
import json
from unittest.mock import Mock

import pytest

from app import retrieval
from app.consult import consult, main
from evaluations.replay import NOW, counts, replay


def test_recorded_e480():
    reviews = replay()
    assert counts(reviews) == dict(skipped=3, quotes=3, verified=0, abstained=3)
    for review, source in zip(reviews[:3], ["hd-01", "hd-05", "hd-01"], strict=True):
        assert review.called and review.raw
        assert review.final.kind == "quote" and review.final.id == source
        assert review.final.text != review.raw
    assert reviews[0].raw.endswith("(id: hd-01)")
    assert reviews[1].raw == reviews[2].raw == "Thiếu căn cứ."
    assert [r.final.reason for r in reviews[3:]] == [
        "nguồn mâu thuẫn", "nguồn quá hạn", "không khớp"]
    assert all(r.raw is None and r.final.text == "Thiếu căn cứ" for r in reviews[3:])


@pytest.mark.parametrize("question,now", [
    ("Thời hạn lưu sổ trực là mấy ngày?", NOW),
    ("Cách kiểm kê cáp", NOW),
    ("Bàn giao ca rồi restart", NOW),
    ("Dán nhãn đầu dây", "2026-12-17T23:59:59Z"),
    ("Bàn giao ca", "2027-01-18T00:00:01Z"),
    ("", NOW), (None, NOW), ("Bàn giao ca", "invalid"),
])
def test_never_forward(question, now):
    responder = Mock()
    review = consult(question, now, responder)
    responder.assert_not_called()
    assert not review.called and review.raw is None
    assert review.final.kind == "abstain" and review.final.id is None
    assert review.final.text == "Thiếu căn cứ"


@pytest.mark.parametrize("error", [OSError(), ValueError()])
def test_fixture_error(monkeypatch, error):
    monkeypatch.setattr(retrieval, "load_public", Mock(side_effect=error))
    responder = Mock()
    assert consult("Bàn giao ca", NOW, responder).final.kind == "abstain"
    responder.assert_not_called()


def test_synthetic_new_evidence(monkeypatch):
    passage = retrieval.load_public()[0].model_copy(update={
        "id": "sample-12", "excerpt": "Ghi tên ca và số phiếu.", "source_ref": "sample-book"})
    monkeypatch.setattr(retrieval, "load_public", lambda: [passage])

    def synthetic(frame):
        hit, = json.loads(frame)["data"]["evidence"]
        return f"{hit['excerpt']} [{hit['id']}]"

    review = consult("Hướng dẫn bàn giao ca", "2027-01-18T00:00:00Z", synthetic)
    assert review.final.kind == "model" and review.called
    assert review.final.text == review.raw == "Ghi tên ca và số phiếu. [sample-12]"
    assert review.final.source_ref == "sample-book"


@pytest.mark.parametrize("output", [
    "Đã khởi động lại máy. [hd-05]", "Chi phí 0 USD. [hd-05]",
    "{text} [hd-01]", "{text} [hd-05] [hd-05]", "{text} (id: hd-05)",
    "{text} [hd-05]\nĐã thực hiện.", "{text}", "", None, {}, TimeoutError("private"),
])
def test_synthetic_fallback(output):
    passage = retrieval.load_public()[-1]
    if isinstance(output, str):
        output = output.format(text=passage.excerpt)
    responder = Mock(return_value=output)
    if isinstance(output, Exception):
        responder.side_effect = output
    review = consult("Khi dán nhãn đầu dây, cần ghi mã gì?", NOW, responder)
    responder.assert_called_once()
    assert review.called and review.final.kind == "quote"
    assert review.final.text == f"{passage.excerpt} [{passage.id}]"
    assert review.final.id == passage.id and review.final.source_ref == passage.source_ref
    assert review.final.observed_at == "2026-12-18T00:00:00Z"
    assert review.final.as_of == "2026-12-19T12:00:00+00:00"
    assert "private" not in repr(review)


def test_cli_only_final(capsys):
    main(["Cách kiểm kê cáp", "--now", "2026-10-10T12:00:00Z"])
    result = json.loads(capsys.readouterr().out)
    assert "raw" not in result and result["kind"] == "quote"
    assert result["id"] == "hd-02" and result["reason"] == "no_responder"


def test_independent_public_counts():
    # Synthetic positive control, false claim and two pre-generation refusals.
    synthetic = Mock(side_effect=[
        "Khi kiểm kê cáp, đối chiếu mã trên hai đầu dây với sơ đồ tủ. [hd-02]",
        "Đã ghi sổ. [hd-01]",
    ])
    results = [
        consult("Quy trình kiểm kê cáp", "2026-10-21T00:00:00Z", synthetic),
        consult("Bàn giao ca gồm những việc gì?", NOW, synthetic),
        consult("Lưu sổ trực mấy ngày?", NOW, synthetic),
        consult("Chi phí kiểm kê cáp?", NOW, synthetic),
    ]
    assert synthetic.call_count == 2
    assert counts(results) == dict(skipped=2, quotes=1, verified=1, abstained=2)
    assert [r.final.kind for r in results] == ["model", "quote", "abstain", "abstain"]


@pytest.mark.parametrize("question,source,answer", [
    ("Ban giao ca can ghi gi?", "hd-01",
     "Ghi giờ nhận ca và những việc còn mở vào sổ trực. [hd-01]"),
    ("Dán nhãn đầu dây bằng gì?", "hd-05",
     "Ghi mã tủ và số cổng ở cả hai đầu dây. [hd-05]"),
])
def test_correct_paraphrase_still_requires_exact_quote(question, source, answer):
    result = consult(question, NOW, lambda _: answer)
    assert result.raw == answer
    assert result.final.kind == "quote" and result.final.id == source
    assert answer != result.final.text
    exact = result.final.text
    assert exact.endswith(f" [{source}]")
    assert consult(question, NOW, lambda _: exact).final.kind == "model"
    assert consult(question, NOW, lambda _: exact + ".").final.kind == "quote"


@pytest.mark.parametrize("question,reason", [
    ("Giao ca cần ghi gì?", "không khớp"),
    ("Đầu dây dán nhãn thế nào?", "không khớp"),
    ("Sổ trực lưu mấy ngày?", "nguồn mâu thuẫn"),
    ("Kiem ke cap can doi chieu gi?", "nguồn quá hạn"),
])
def test_public_variant_skipped(question, reason):
    result = consult(question, NOW, lambda _: pytest.fail("unexpected call"))
    assert not result.called and result.final.kind == "abstain"
    assert result.final.reason == reason


def test_public_display_and_raw_separation():
    from evaluations.pilot import QUESTIONS

    expected = [
        "Khi bàn giao ca, ghi giờ nhận ca và các việc còn mở vào sổ trực. [hd-01]",
        "Dán nhãn đầu dây bằng mã tủ và số cổng ở cả hai đầu. [hd-05]",
    ]
    expected += [expected[0]] + ["Thiếu căn cứ"] * 3
    for reviews in (replay(), [consult(q, NOW) for q in QUESTIONS]):
        assert [r.final.text for r in reviews] == expected
        assert all(not r.called and r.raw is None for r in reviews[3:])
