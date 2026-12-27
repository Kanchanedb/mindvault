"""Check the archived observations independently of the model-free database replay."""

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "next/api/eval"


def read(name):
    return json.loads((REPORTS / name).read_text())


class VisionEvidenceChecks(unittest.TestCase):
    def test_soup_example_preserves_the_error_and_its_source(self):
        # Verify the archived observation, without requiring a new model to make the same mistake.
        report = read("ocr-vision-soup.json")
        self.assertEqual(report["reference"], "Simmer the soup for 35 minutes.")
        clear, blurred = report["cases"]
        for case, name, minutes in ((clear, "soup-clear.png", 35), (blurred, "soup-blurred.png", 95)):
            self.assertEqual(case["file"], name)
            pixels = (ROOT / "assets" / name).read_bytes()
            self.assertEqual(hashlib.sha256(pixels).hexdigest(), case["sha256"])
            self.assertEqual(case["ocr"], f"Simmer the soup for {minutes} minutes.")
            self.assertEqual(case["excerpts"], [case["ocr"]])
            self.assertEqual(case["answer"], f"{minutes} minutes [1]")
            self.assertEqual(case["image_read"], "35 minutes")

    def test_same_images_and_queries_with_recomputed_first_hits(self):
        original = read("vision-smoke-2026-12-17-original.json")
        revised = read("vision-smoke-2026-12-17.json")
        self.assertNotEqual(original["prompt"], revised["prompt"])
        self.assertEqual(original["models"], revised["models"])
        for report, hits in ((original, 6), (revised, 10)):
            self.assertEqual(len(report["images"]), 4)
            for name, image in report["images"].items():
                digest = hashlib.sha256((ROOT / "assets" / name).read_bytes()).hexdigest()
                self.assertEqual(digest, image["sha256"])
                self.assertEqual(image["ocr"], original["images"][name]["ocr"])
            trials = report["trials"]
            self.assertEqual(len({t["query"] for t in trials}), 12)
            for trial, base in zip(trials, original["trials"], strict=True):
                for field in ("query", "target", "kind", "text_only"):
                    self.assertEqual(trial[field], base[field])
            for kind, summary in report["summary"].items():
                rows = [t for t in trials if kind == "all" or t["kind"] == kind]
                self.assertEqual(len(rows), summary["queries"])
                for mode in ("text_only", "vision_assisted"):
                    first = sum(t[mode]["results"][:1] == [t["target"]] for t in rows)
                    self.assertEqual(first, summary[mode + "_first"])
            self.assertEqual(report["summary"]["all"]["text_only_first"], 3)
            self.assertEqual(report["summary"]["all"]["vision_assisted_first"], hits)

    def test_live_ask_citation_is_in_ocr_and_abstentions_have_no_citations(self):
        answers = read("vision-answers-2026-12-17.json")
        images = read(answers["inputs"])["images"]
        self.assertEqual(len(answers["cases"]), 3)
        for case in answers["cases"]:
            self.assertTrue(case["retrieved_visually"] and case["answer_passed"])
            if term := case["expected_ocr_term"]:
                citation, = case["citations"]
                self.assertEqual(citation["file"], case["target"])
                self.assertIn(citation["excerpt"], images[case["target"]]["ocr"])
                self.assertIn(term, citation["excerpt"])
                self.assertIn(term, case["reply"])
            else:
                self.assertFalse(case["citations"])
                self.assertIn(case["target"], case["uncited"])
