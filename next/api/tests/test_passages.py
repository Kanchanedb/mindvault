import unittest

from app.passages import PASSAGE_CHARS, select_passages


class PassageTests(unittest.TestCase):
    def test_late_subject_and_adjacent_details_survive_in_verbatim_passage(self):
        preamble = "The saved screenshot is from my library. " * 80
        detail = "Moringa Dal recipe:\nSimmer lentils.\n\nCoconut Stir-Fry: add grated coconut."
        text = preamble + "\n" + detail
        self.assertIn(detail, select_passages(text, "What recipes did I save?")[0])

    def test_distinctive_terms_outrank_repeated_generic_terms(self):
        preamble = "Add a project and select the project owner. " * 70
        target = "Project recovery checklist: restore the local database."
        text = preamble + "\n" + target
        self.assertIn(target, select_passages(text, "What's in the project recovery checklist?", 1)[0])

    def test_unpunctuated_long_ocr_retrieves_late_match_with_bounded_quotes(self):
        text = "spacer " * 500 + "calibrate the thermometer before use " + "spacer " * 400
        passages = select_passages(text, "How do I calibrate the thermometer?")
        self.assertIn("calibrate the thermometer", passages[0])
        self.assertTrue(all(p in text and len(p) <= PASSAGE_CHARS for p in passages))

    def test_numbered_list_continues_beyond_a_single_passage(self):
        items = [f"{n}. Inspect item {n} for wear and log any visible defects before starting."
                 for n in range(1, 15)]
        text = ("Archive. " * 150) + "\nInspection checklist\n" + "\n".join(items)
        result = select_passages(text, "Show the inspection checklist")
        self.assertGreater(len(result), 1)
        self.assertTrue(all(any(item in p for p in result) for item in items))
        self.assertTrue(all(p in text and len(p) <= PASSAGE_CHARS for p in result))

    def test_complete_short_source_preserves_all_unnumbered_items_and_footer(self):
        headings = ["Moringa Dal recipe", "Coconut Stir-Fry", "Moringa Chapati", "Moringa Leaf Soup"]
        entries = [heading + ":\n" + ("Fold the chopped leaves into the mixture. " * 7)
                   for heading in headings]
        text = "Saved on December 11.\n" + "\n".join(entries) + "\nDinner videos and ratings"
        self.assertTrue(PASSAGE_CHARS < len(text) < 3 * PASSAGE_CHARS)
        self.assertEqual(select_passages(text, "What recipes did I save?"), [text])

    def test_long_source_keeps_unnumbered_continuation_and_preceding_date(self):
        entries = ["Moringa Dal recipe", "Coconut Stir-Fry", "Moringa Chapati", "Moringa Leaf Soup"]
        detail = "\n".join(heading + ":\n" + ("Fold the chopped leaves into the mixture. " * 5)
                            for heading in entries)
        text = ("An older note. " * 180) + "\nDecember 11\n" + detail + "\nVideo ratings"
        passages = select_passages(text, "What recipes did I save?")
        self.assertIn("December 11\nMoringa Dal recipe", passages[0])
        for heading in entries:
            self.assertTrue(any(heading in passage for passage in passages))

    def test_matched_instruction_keeps_previous_sentence_with_named_subject(self):
        text = ("Archive notes. " * 160) + "\nMoringa Dal: simmer lentils with leaves. One recipe uses a pressure cooker."
        result = select_passages(text, "What recipes did I save?")
        self.assertIn("Moringa Dal: simmer lentils with leaves. One recipe", result[0])

    def test_semantic_only_source_stays_available_with_no_lexical_match(self):
        text = "\n".join(f"Chapter {i}: contracts expire after thirty days." for i in range(150))
        result = select_passages(text, "When does my agreement terminate?")
        self.assertEqual(len(result), 3)
        self.assertIn("Chapter 149", result[-1])
        self.assertTrue(all(p in text and len(p) <= PASSAGE_CHARS for p in result))

    def test_short_semantic_only_source_includes_its_end(self):
        text = "\n".join(f"Section {i}. A contract expires after thirty days." for i in range(18))
        result = select_passages(text, "When does my agreement terminate?")
        self.assertIn("Section 17.", result[-1])

    def test_empty_ocr_and_zero_budget(self):
        self.assertEqual(select_passages(" \n ", "thermometer"), [])
        self.assertEqual(select_passages("content", "question", limit=0), [])
