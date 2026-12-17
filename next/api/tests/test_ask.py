import json
import unittest
from unittest.mock import Mock, patch

import requests
from app import ask, main


def screenshot(name, text, **fields):
    return {"id": name, "original_name": name, "extracted_text": text, **fields}


def model_response(payload):
    response = Mock()
    response.json.return_value = {"message": {"content": json.dumps(payload)}}
    return response


class AskTests(unittest.TestCase):
    def test_ask_returns_late_recipe_and_only_its_actual_source(self):
        recipe = "Moringa Dal recipe with fresh leaves."
        sources = [
            screenshot("worksheet.png", "A worksheet about writing prompts."),
            screenshot("cookbook.png", "Page layout instructions. " * 115 + recipe),
        ]
        with patch.object(main, "hybrid_search", return_value=sources), \
             patch.object(ask.requests, "post", side_effect=[
                 model_response({"items": [recipe]}), model_response({"supported_ids": [1]})
             ]) as chat:
            result = main.ask_mindvault(main.AskQuestion(question="What recipes did I save?"))
        prompt = chat.call_args_list[0].kwargs["json"]["messages"][1]["content"]
        self.assertIn(recipe, prompt)
        self.assertEqual(result["answer"], recipe + " [2]")
        self.assertEqual([(s["id"], s["citation_number"], s["excerpt"]) for s in result["sources"]],
                         [("cookbook.png", 2, recipe)])

    def test_model_abstention_does_not_promote_topical_screenshot(self):
        source = screenshot("soup.png", "Moringa Soup simmers for 12 minutes.")
        with patch.object(ask.requests, "post", side_effect=[model_response({"items": []}), model_response({"supported_ids": []})]):
            result = ask.answer_from_library("How many calories are in Moringa Soup?", [source])
        self.assertEqual(result, {"answer": ask.NO_EVIDENCE, "sources": []})

    def test_failed_model_can_show_matching_evidence_beyond_first_result(self):
        target = "The hiking checklist calls for a headlamp."
        sources = [screenshot("other.png", "Discussion prompts for project teams."), screenshot("field.png", target)]
        with patch.object(ask.requests, "post", side_effect=requests.ConnectionError):
            result = ask.answer_from_library("Find the hiking checklist", sources)
        self.assertIn("matching passage", result["answer"])
        self.assertIn(target + " [2]", result["answer"])
        self.assertEqual([s["id"] for s in result["sources"]], ["field.png"])

    def test_model_error_with_no_relevant_passage_returns_no_cards(self):
        source = screenshot("other.png", "Templates for project management.")
        with patch.object(ask.requests, "post", side_effect=requests.Timeout):
            result = ask.answer_from_library("Which recipes did I save?", [source])
        self.assertEqual(result["sources"], [])
        self.assertIn("Local chat", result["answer"])

    def test_no_readable_evidence_skips_generation(self):
        with patch.object(ask.requests, "post") as chat:
            result = ask.answer_from_library("What did I save?", [screenshot("blank.png", "")])
        chat.assert_not_called()
        self.assertEqual(result["sources"], [])

    def test_note_only_quotes_are_labeled_and_raw_brackets_cannot_add_source_cards(self):
        note = "I want to discuss slide [2] at the workshop."
        sources = [screenshot("slide.png", "", why_saved=note), screenshot("other.png", "Email tips.")]
        with patch.object(ask.requests, "post", side_effect=[model_response({"items": [note]}),
                                                                    model_response({"supported_ids": [1]})]):
            result = ask.answer_from_library("Why did I save the workshop slide?", sources)
        self.assertIn("Your note: " + note, result["answer"])
        self.assertEqual([s["id"] for s in result["sources"]], ["slide.png"])

    def test_only_verified_items_make_it_into_a_multi_source_answer(self):
        sources = [screenshot("one.png", "The first hike is on Monday."),
                   screenshot("two.png", "The second hike is on Friday.")]
        with patch.object(ask.requests, "post", side_effect=[
            model_response({"items": ["Monday", "Tuesday", "Friday"]}), model_response({"supported_ids": [1, 2]})
        ]):
            result = ask.answer_from_library("When are the hikes?", sources)
        self.assertNotIn("Tuesday", result["answer"])
        self.assertEqual([s["id"] for s in result["sources"]], ["one.png", "two.png"])
