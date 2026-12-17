"""A visual hint can help file a screenshot without becoming a cited fact."""
import unittest
from unittest.mock import patch

from app import ask, category_matching


def recipe(text=""):
    return {
        "id": "sample", "title": "", "original_name": "sample.png",
        "extracted_text": text, "tags": [], "why_saved": "",
        "visual_context": {
            "description": "A rice recipe that says to simmer for 45 minutes.",
            "topics": ["cooking", "rice"], "titles": ["Long simmer"],
        },
    }


class VisionEvidenceTests(unittest.TestCase):
    question = "How long should the rice simmer?"

    def test_visual_hint_can_suggest_a_category_but_cannot_answer_alone(self):
        category = category_matching.prepare({"name": "Recipes", "keywords": ["rice", "cooking"],
                                              "description": ""})
        row = recipe()
        self.assertEqual(category_matching.rank({**row, "visual_context": None}, [category], {}, ()), [])
        [match] = category_matching.rank(row, [category], {}, ())
        self.assertEqual(match["category"], "Recipes")
        self.assertEqual(match["confidence"], "possible")
        with patch.object(ask, "local_chat") as chat:
            reply = ask.answer_from_library(self.question, [row])
        self.assertEqual(reply, {"answer": ask.NO_EVIDENCE, "sources": []})
        chat.assert_not_called()

    def test_conflicting_description_does_not_change_passages_or_prompt(self):
        row = recipe("Simmer the rice for 15 minutes.")
        choices, blocks = ask.collect_evidence(self.question, [row])
        self.assertEqual((choices, blocks), ask.collect_evidence(
            self.question, [{**row, "visual_context": None}]))
        self.assertEqual([choice.text for choice in choices.values()], [row["extracted_text"]])
        self.assertIn("15 minutes", " ".join(blocks))
        self.assertNotIn("45 minutes", " ".join(blocks))
