"""Check the paired search protocol on invented data only."""
import unittest
from unittest.mock import MagicMock, patch

from app import services, visual_retrieval
from eval import library_probes as probes


class LibraryProbeTests(unittest.TestCase):
    def test_saved_text_slice_never_uses_descriptions_or_search_results(self):
        self.assertEqual(probes.ocr_query(""), "")
        self.assertEqual(probes.ocr_query("Show me a red mug"), "red mug")
        self.assertEqual(probes.ocr_query("one two three four five six seven eight"), "three four five six")

    def test_only_first_five_distinct_originals_count(self):
        results = [{"id": i} for i in range(6)]
        self.assertEqual(probes.target_rank("4", results), (5, 5))
        self.assertEqual(probes.target_rank("5", results), (None, 5))
        self.assertEqual(probes.target_rank("8", []), (None, 0))
        with self.assertRaises(ValueError):
            probes.target_rank("1", results[:1] * 2)

    def test_fixed_vectors_read_only_search_and_pairing(self):
        db = MagicMock()
        samples = [{"query": "Find the red mug", "target": "1", "group": "appearance"}]
        fake_vector = [0.5]
        with (patch("app.database.connect") as connect,
              patch.object(services, "keyword_search", return_value=[]) as words,
              patch.object(services, "vector_search", return_value=[]) as text,
              patch.object(services, "visual_search", return_value=[]) as visual,
              patch.object(services, "embed", side_effect=AssertionError("Must use frozen vector"))):
            connect.return_value.__enter__.return_value = db
            results = probes.retrieve(samples, {"red mug": fake_vector})
            self.assertIn("READ ONLY", db.execute.call_args.args[0])
            words.assert_called_once_with("red mug", 10)
            text.assert_called_once_with(fake_vector, 10)
            visual.assert_called_once_with("red mug", fake_vector, 10)
            with self.assertRaises(KeyError):
                probes.retrieve(samples, {})
        self.assertIs(services.connect, visual_retrieval.connect)
        self.assertEqual(results, [{"rank": None, "count": 0}])
        self.assertEqual(probes.paired_rows(samples, results, [{"rank": 2, "count": 3}]), [
            {"group": "appearance", "before": None, "before_count": 0, "after": 2, "after_count": 3},
        ])
        with self.assertRaises(ValueError):
            probes.paired_rows(samples, results, [])

    def test_ocr_diagnostic_uses_normalized_subject_and_only_returns_counts(self):
        db = MagicMock()
        db.execute.return_value.fetchone.return_value = {"total": 3, "shared": 1}
        probe = {"query": "Show me the white coffee mug", "target": "sample"}
        self.assertEqual(probes.ocr_overlap(db, probe), (1, 3))
        self.assertEqual(db.execute.call_args.args[1], ("white coffee mug", "sample"))
        db.execute.return_value.fetchone.return_value = None
        with self.assertRaises(ValueError):
            probes.ocr_overlap(db, probe)

    def test_new_first_hits_can_come_from_the_exact_text_rule(self):
        pairs = [
            {"before": 3, "after": 1, "group": "ocr"},
            {"before": None, "after": 1, "group": "appearance"},
            {"before": 1, "after": 1, "group": "appearance"},
        ]
        winners = [{"title": "private"}, {"visual_match": {"description": "private"}}, {"title": "private"}]
        self.assertEqual(probes.first_place_breakdown(pairs, winners), {
            "appearance": {"with_visual_match": 1, "without_visual_match": 0},
            "ocr": {"with_visual_match": 0, "without_visual_match": 1},
        })
