import json
import unittest

from eval.library_retrieval import summarize


def trial(before, after, group="appearance", before_count=5, after_count=5):
    return dict(group=group, before=before, after=after,
                before_count=before_count, after_count=after_count)


class LibraryRetrievalTests(unittest.TestCase):
    def test_counts_paired_rank_changes_and_distinguishes_misses_from_empty_searches(self):
        rows = [
            trial(None, 1, before_count=0),
            trial(1, 2),
            trial(5, None),
            trial(None, None, after_count=0),
            trial(3, 1, "ocr"),
            trial(1, 1, "ocr", 1, 1),
        ]
        results = summarize(rows)
        self.assertEqual(results["appearance"], {
            "queries": 4,
            "before": {"hit_at_1": 1, "hit_at_5": 2, "mrr_at_5": 0.3, "zero_results": 1, "wrong_first": 2},
            "after": {"hit_at_1": 1, "hit_at_5": 2, "mrr_at_5": 0.375, "zero_results": 1, "wrong_first": 2},
            "first_gained": 1, "first_lost": 1, "top5_gained": 1, "top5_lost": 1,
            "improved": 1, "same": 1, "worse": 2,
        })
        self.assertEqual(results["ocr"]["before"]["mrr_at_5"], 0.6667)
        self.assertEqual(results["overall"]["before"]["mrr_at_5"], 0.4222)
        self.assertEqual(results["overall"]["after"]["mrr_at_5"], 0.5833)
        for group in results.values():
            self.assertEqual(group["improved"] + group["same"] + group["worse"], group["queries"])
            for arm in ("before", "after"):
                counts = group[arm]
                self.assertEqual(counts["hit_at_1"] + counts["wrong_first"] + counts["zero_results"],
                                 group["queries"])

    def test_empty_group_has_fixed_schema(self):
        summary = summarize([trial(None, 5)])
        self.assertEqual(set(summary), {"appearance", "ocr", "overall"})
        self.assertEqual(summary["appearance"], summary["overall"])
        self.assertEqual(summary["ocr"]["queries"], 0)
        self.assertEqual(summary["ocr"]["after"]["mrr_at_5"], 0.0)
        self.assertEqual(summary["appearance"]["top5_gained"], 1)
        self.assertEqual(summary["appearance"]["first_gained"], 0)

    def test_private_metadata_cannot_add_output_fields_or_change_scores(self):
        clean = trial(2, 1)
        private = {
            **clean, "query": "PRIVATE", "id": "PRIVATE", "filename": "PRIVATE",
            "PRIVATE": {"visual_context": ["PRIVATE"]}, "overall": "PRIVATE",
            "before_results": [object()], "wrong_first": 10000,
        }
        result = summarize([private])
        self.assertEqual(result, summarize([clean]))
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_rejects_bad_or_missing_fields_without_echoing_input(self):
        base = trial(1, 1)
        for change in ({"group": "PRIVATE"}, {"group": ["PRIVATE"]}, {"before": "PRIVATE"},
                       {"after": True}, {"before": 0}, {"after": 6}, {"before": 1.0},
                       {"before_count": False}, {"after_count": 6}, {"before_count": -1},
                       {"after_count": 0}, {"after": 4, "after_count": 3}):
            with self.assertRaises(ValueError) as error:
                summarize([{**base, **change, "query": "PRIVATE"}])
            self.assertNotIn("PRIVATE", str(error.exception))
        for field in base:
            with self.assertRaises(ValueError):
                summarize([{k: v for k, v in base.items() if k != field}])
