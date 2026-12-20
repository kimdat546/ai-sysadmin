"""Public data only. Exercise the actual retrieval and final response paths."""
import json
import unittest
from unittest.mock import patch

from app import retrieval
from evaluations import cloud_consult as trial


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
