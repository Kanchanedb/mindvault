"""Verify the aggregate replay against the published post-rescan baseline."""
import json
import unittest
from pathlib import Path

REPORTS = Path(__file__).resolve().parents[1] / "next/api/eval"
COUNTS = {"queries", "improved", "same", "worse", "first_gained", "first_lost", "top5_gained", "top5_lost"}
HITS = {"hit_at_1", "hit_at_5", "zero_results", "wrong_first"}


class RankingReplayTests(unittest.TestCase):
    def check_counts(self, row, fields, n):
        for key in fields:
            self.assertIs(type(row[key]), int)
            self.assertTrue(0 <= row[key] <= n)

    def check_scores(self, scores, n):
        self.assertEqual(set(scores), HITS | {"mrr_at_5"})
        self.check_counts(scores, HITS, n)
        first, five = scores["hit_at_1"], scores["hit_at_5"]
        self.assertEqual(first + scores["wrong_first"] + scores["zero_results"], n)
        self.assertTrue(first <= five <= n - scores["zero_results"])
        # Every non-first hit contributes between 1/5 and 1/2. Misses add zero.
        mrr = scores["mrr_at_5"]
        self.assertIs(type(mrr), float)
        self.assertLessEqual(round((first + (five - first) / 5) / n, 4), mrr)
        self.assertLessEqual(mrr, round((first + (five - first) / 2) / n, 4))

    def test_ranking_replay(self):
        prior = json.loads((REPORTS / "library-retrieval-2026-12-17.json").read_text())
        report = json.loads((REPORTS / "ranking-replay-2026-12-17.json").read_text())
        self.assertEqual(set(report), {"ask", "library", "additional_text"})
        controls = report.pop("additional_text")
        self.assertEqual(set(controls), {"ask", "library"})
        for result in controls.values():
            self.assertEqual(set(result), COUNTS | {"before", "after"})
            self.check_counts(result, COUNTS, 77)
            self.assertEqual(result["queries"], 77)
            self.assertEqual(result["improved"] + result["same"] + result["worse"], 77)
            for arm, hits in (("before", 72), ("after", 76)):
                self.check_scores(result[arm], 77)
                self.assertEqual(result[arm]["hit_at_1"], hits)
                self.assertEqual(result[arm]["hit_at_5"], 77)
            self.assertEqual(result["first_gained"] - result["first_lost"], 4)
            self.assertEqual(result["top5_gained"] + result["top5_lost"], 0)
        for mode, groups in report.items():
            self.assertEqual(set(groups), {"appearance", "ocr", "overall"})
            for name, group in groups.items():
                n = prior[mode][name]["queries"]
                self.assertEqual(set(group), COUNTS | {"before", "after"})
                self.check_counts(group, COUNTS, n)
                self.assertEqual(group["queries"], n)
                self.assertEqual(group["improved"] + group["same"] + group["worse"], n)
                before, after = group["before"], group["after"]
                self.assertEqual(before, prior[mode][name]["after"])
                self.check_scores(before, n)
                self.check_scores(after, n)
                self.assertLessEqual(group["improved"], min(n - before["hit_at_1"], after["hit_at_5"]))
                self.assertLessEqual(group["worse"], min(n - after["hit_at_1"], before["hit_at_5"]))
                for metric, prefix in (("hit_at_1", "first"), ("hit_at_5", "top5")):
                    gained, lost = group[prefix + "_gained"], group[prefix + "_lost"]
                    self.assertEqual(after[metric] - before[metric], gained - lost)
                    self.assertLessEqual(gained, min(n - before[metric], group["improved"]))
                    self.assertLessEqual(lost, min(before[metric], group["worse"]))

            total = groups["overall"]
            self.assertEqual(total["after"]["hit_at_1"], 151)
            self.assertEqual(total["after"]["hit_at_5"], 159)
            self.assertEqual(total["worse"], 0)
            parts = [groups["appearance"], groups["ocr"]]
            for key in COUNTS:
                self.assertEqual(total[key], sum(part[key] for part in parts))
            for arm in ("before", "after"):
                for key in HITS:
                    self.assertEqual(total[arm][key], sum(part[arm][key] for part in parts))
                # The published means are rounded to four places independently.
                weighted = sum(part[arm]["mrr_at_5"] * part["queries"] for part in parts)
                self.assertAlmostEqual(total[arm]["mrr_at_5"], weighted / total["queries"], delta=0.0001)
