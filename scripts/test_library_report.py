"""Check the published aggregates without access to any private material."""
import json
import unittest
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "next/api/eval/library-retrieval-2026-12-17.json"


class LibraryReportTests(unittest.TestCase):
    def test_fixed_numeric_schema_and_paired_counts(self):
        report = json.loads(REPORT.read_text())
        self.assertEqual(set(report), {"coverage", "ask", "library", "overlap", "new_first_hits_ask"})
        self.assertEqual(report["coverage"], {
            "originals": 80, "descriptions_before": 5, "descriptions_after": 80,
            "visual_vectors_before": 5, "visual_vectors_after": 80,
            "unchanged_files": 80, "unchanged_nonvisual_rows": 80,
        })
        gains = report["new_first_hits_ask"]
        self.assertEqual(set(gains), {"appearance", "ocr"})
        for name, counts in gains.items():
            self.assertEqual(set(counts), {"with_visual_match", "without_visual_match"})
            self.assertTrue(all(type(n) is int and n >= 0 for n in counts.values()))
            self.assertEqual(sum(counts.values()), report["ask"][name]["first_gained"])
        overlap = report["overlap"]
        self.assertEqual(set(overlap), {"with_any_shared_stem", "below_half", "half_or_more"})
        self.assertEqual(overlap["with_any_shared_stem"], 73)
        parts = [overlap["below_half"], overlap["half_or_more"]]
        self.assertEqual([p["queries"] for p in parts], [48, 32])
        for part in parts:
            self.assertEqual(set(part), {"queries", "first_before", "first_after"})
            for value in part.values():
                self.assertIs(type(value), int)
                self.assertTrue(0 <= value <= part["queries"])
        for arm in ("before", "after"):
            self.assertEqual(sum(p["first_" + arm] for p in parts),
                             report["ask"]["appearance"][arm]["hit_at_1"])
        for mode in ("ask", "library"):
            groups = report[mode]
            self.assertEqual(set(groups), {"appearance", "ocr", "overall"})
            for name, n in (("appearance", 80), ("ocr", 79), ("overall", 159)):
                with self.subTest(mode=mode, group=name):
                    row = groups[name]
                    self.assertEqual(set(row), {
                        "queries", "before", "after", "first_gained", "first_lost",
                        "top5_gained", "top5_lost", "improved", "same", "worse",
                    })
                    self.assertEqual(row["queries"], n)
                    self.assertEqual(row["improved"] + row["same"] + row["worse"], n)
                    for key, value in row.items():
                        if key not in ("before", "after"):
                            self.assertIs(type(value), int)
                            self.assertTrue(0 <= value <= n)
                    for arm in ("before", "after"):
                        scores = row[arm]
                        self.assertEqual(set(scores), {
                            "hit_at_1", "hit_at_5", "mrr_at_5", "zero_results", "wrong_first",
                        })
                        for key, value in scores.items():
                            if key == "mrr_at_5":
                                self.assertIs(type(value), float)
                                self.assertTrue(0 <= value <= 1)
                            else:
                                self.assertIs(type(value), int)
                                self.assertTrue(0 <= value <= n)
                        self.assertEqual(scores["zero_results"] + scores["wrong_first"] + scores["hit_at_1"], n)
                        self.assertLessEqual(scores["hit_at_1"], scores["hit_at_5"])
                        self.assertLessEqual(scores["hit_at_5"] + scores["zero_results"], n)
                    for metric, prefix in (("hit_at_1", "first"), ("hit_at_5", "top5")):
                        self.assertEqual(row["after"][metric] - row["before"][metric],
                                         row[prefix + "_gained"] - row[prefix + "_lost"])
                        self.assertLessEqual(row[prefix + "_gained"], row["improved"])
                        self.assertLessEqual(row[prefix + "_lost"], row["worse"])
            for arm in ("before", "after"):
                for metric in ("hit_at_1", "hit_at_5", "wrong_first", "zero_results"):
                    self.assertEqual(groups["overall"][arm][metric],
                                     groups["appearance"][arm][metric] + groups["ocr"][arm][metric])
