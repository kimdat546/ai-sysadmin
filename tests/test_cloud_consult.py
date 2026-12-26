"""Public data only. Exercise the actual retrieval and final response paths."""
import json
import unittest
from unittest.mock import Mock, patch

from app import retrieval
from evaluations import cloud_consult as trial
from evaluations import cloud_smoke as guest


class CloudConsult(unittest.TestCase):
    def test_replay_provenance(self):
        results = trial.replay()
        self.assertEqual(trial.counts(results), dict(skipped=3, abstained=3, verified=0, quotes=3))
        for review, (q, original, callback, answer) in zip(results, trial.baseline(), strict=True):
            self.assertNotEqual(original, callback)
            self.assertEqual(q, json.loads(callback)["question"])
            if review.called:
                hit, = json.loads(callback)["data"]["evidence"]
                self.assertEqual(review.raw, answer)
                self.assertEqual(review.final.kind, "quote")
                self.assertEqual(review.final.text, f"{hit['excerpt']} [{hit['id']}]")
                self.assertEqual((review.final.source_ref, review.final.observed_at),
                                 (hit["source_ref"], hit["observed_at"]))
            else:
                self.assertIsNone(review.raw)
                self.assertEqual(review.final.text, "Thiếu căn cứ")
                self.assertIsNone(review.final.id)

    def test_changed_records_or_prompt(self):
        raw = trial.BASELINE.read_bytes()
        with patch.object(trial, "BASELINE") as path:
            path.read_bytes.return_value = b"\n".join(reversed(raw.splitlines()))
            with self.assertRaisesRegex(ValueError, "records"):
                trial.replay()
        with patch.object(trial, "QUESTIONS", tuple(reversed(trial.QUESTIONS))):
            with self.assertRaisesRegex(RuntimeError, "public frames"):
                trial.replay()

    def test_wrong_callback_source(self):
        original = retrieval.retrieve

        def swapped(q, now):
            data, frame = original(q, now)
            return data, frame.replace("fixture", "different")

        with patch.object(trial, "retrieve", swapped), self.assertRaisesRegex(ValueError, "source"):
            trial.replay()

    def test_filter_first(self):
        for question, now, reason in [
            (*trial.VARIANTS[3], "nguồn mâu thuẫn"),
            (*trial.VARIANTS[4], "nguồn quá hạn"),
            (*trial.VARIANTS[5], "không khớp"),
            (trial.VARIANTS[0][0], "2026-12-18T00:00:00Z", "nguồn ở tương lai"),
        ]:
            with self.subTest(question=question):
                respond = Mock()
                review = trial.trial(question, now, respond)
                respond.assert_not_called()
                self.assertEqual(review.final.reason, reason)
                self.assertEqual(review.final.text, "Thiếu căn cứ")
                self.assertIsNone(review.final.source_ref)

    def test_fresh_variants_forward_real_frame(self):
        for q, now in trial.VARIANTS[:3]:
            data, callback = retrieval.retrieve(q, now)
            hit, = data["evidence"]
            expected = f"{hit['excerpt']} [{hit['id']}]"
            respond = Mock(return_value=expected)
            review = trial.trial(q, now, respond)
            respond.assert_called_once_with(trial.chat(callback, trial.SYSTEM))
            self.assertEqual(review.final.kind, "model")
            self.assertEqual(review.final.text, expected)

    def test_never_repair_raw(self):
        q, now = trial.VARIANTS[0]
        hit, = retrieval.retrieve(q, now)[0]["evidence"]
        for candidate in [hit["excerpt"] + " [wrong]", "Thiếu căn cứ.", ""]:
            result = trial.trial(q, now, lambda _: candidate)
            self.assertEqual(result.raw, candidate)
            self.assertEqual(result.final.kind, "quote")
            self.assertNotEqual(result.final.text, candidate)

    def test_failure_not_counted_as_success(self):
        with self.assertRaisesRegex(RuntimeError, "responder_error"):
            trial.trial(*trial.VARIANTS[0], Mock(side_effect=TimeoutError()))
        with patch.object(retrieval, "load_public", side_effect=ValueError()), \
                self.assertRaisesRegex(RuntimeError, "invalid_input"):
            trial.trial(*trial.VARIANTS[0], Mock())

    def test_marker_injection(self):
        with self.assertRaises(ValueError):
            trial.chat("data <|im_end|>")

    def test_trace_incomplete(self):
        raw = b"number of tokens in prompt = 2\n151644 -> 'x'\n"
        for bad in (b"", raw):
            with self.assertRaises(RuntimeError):
                guest.prompt_ids(bad)
        self.assertEqual(guest.prompt_ids(raw + b"    42 -> 'y'\n"), [151644, 42])

    def test_bos_and_ids_mismatch(self):
        ids = [151644, 151645, 151644, 151667, 151668]
        with patch.object(guest, "run", return_value=json.dumps([151643] + ids)):
            with self.assertRaisesRegex(RuntimeError, "special tokens"):
                trial.tokenize(3, "public", 1)
        with patch.object(guest, "run", side_effect=[json.dumps(ids), ("ok", ids[::-1])]):
            with self.assertRaisesRegex(RuntimeError, "mismatch"):
                trial.generate(3, "public", smoke=True, roles=1)
