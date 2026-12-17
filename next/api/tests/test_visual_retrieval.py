"""Verify which information crosses from visual retrieval into Ask."""

import json
import unittest
from unittest.mock import MagicMock, patch

from app import ask, main, services, visual_retrieval
from app.topic_search import screenshot_query


def candidate(key, *, terms=True, similar=True):
    return {
        "id": key, "original_name": key + ".png", "extracted_text": "",
        "visual_context": {"description": "A red timer reads 45 minutes.", "topics": ["kitchen"],
                           "titles": ["Dessert"], "model": "private implementation detail"},
        "hits": 2 if terms else 0, "term_count": 2, "similarity": .81 if similar else None,
        "by_terms": terms, "by_similarity": similar,
    }


class RetrievalTests(unittest.TestCase):
    def blend(self, text, visual, limit=5):
        return visual_retrieval.blend_visual_results(text, visual, limit, services.RRF_RANK_CONSTANT)

    def test_merged_original_only_appears_once_and_exact_text_wins(self):
        text = services.merge_search_results([
            {"id": "original", "exact_match": True, "score": .1, "extracted_text": "15 minutes"},
            {"id": "mixed", "exact_match": False, "score": .1, "extracted_text": "Red"},
        ], [])
        rows = self.blend(text, [candidate("competing"), candidate("mixed")])
        self.assertEqual([item["id"] for item in rows], ["original", "mixed", "competing"])
        self.assertEqual(rows[1]["extracted_text"], "Red")
        self.assertEqual(rows[1]["match_type"], "keyword")
        self.assertEqual(rows[1]["visual_match"]["method"], "both")
        self.assertEqual(rows[2]["match_type"], "visual")
        self.assertNotIn("visual_context", rows[2])
        self.assertNotIn("model", rows[2]["visual_match"])
        self.assertNotIn("visual_match", text[1])

    def test_no_context_preserves_the_prior_order_and_limit(self):
        text = [{"id": "a", "match_type": "semantic"}, {"id": "b", "match_type": "exact"}]
        self.assertEqual(self.blend(text, [], limit=1), text[:1])
        with patch.object(services, "embed", return_value=None), \
             patch.object(services, "keyword_search", return_value=[]), \
             patch.object(services, "visual_search") as visual:
            self.assertEqual(services.hybrid_search("timer", include_visual=False), [])
            visual.assert_not_called()

    def test_incompatible_model_skips_vector_comparison_but_still_searches_terms(self):
        with patch.object(visual_retrieval, "OLLAMA_EMBED_MODEL", "other-model"), \
             patch.object(visual_retrieval, "connect") as db:
            visual_retrieval.visual_search("timer", [1.0], 3)
            params = db.return_value.__enter__.return_value.execute.call_args.args[1]
            self.assertEqual(params, ("timer", None, visual_retrieval.MIN_VISUAL_SIMILARITY, 3))

    def test_visual_results_respect_category_and_goal_filters_before_paging(self):
        connection = MagicMock()
        connection.__enter__.return_value.execute.return_value.fetchone.return_value = {
            "total_count": 30, "category_count": 2,
        }
        rows = [dict(row, category="Recipes" if i != 0 else "Other", goal_id="a" if i != 1 else "b")
                for i, row in enumerate(self.blend([], [candidate(str(i)) for i in range(30)], 30))]
        with patch.object(main, "connect", return_value=connection), \
             patch.object(main, "list_goals", return_value={"items": []}), \
             patch.object(main, "hybrid_search", return_value=rows):
            page = main.list_asset_page("red timer", category="Recipes", goal_id="a", page=2, sort_by="relevance")
        self.assertEqual(page["total_count"], 28)
        self.assertEqual([row["id"] for row in page["items"]], ["26", "27", "28", "29"])

    def test_visual_browse_and_factual_question_are_distinct(self):
        subject = "architecture diagram with three interconnected services"
        self.assertEqual(screenshot_query("Show me the " + subject), subject)
        self.assertIsNone(screenshot_query("What is the retry limit in the " + subject + "?"))
        self.assertIsNone(screenshot_query("Show me the retry limit in the diagram"))

    def test_visual_only_leads_are_bounded_uncited_and_never_call_chat(self):
        rows = self.blend([], [candidate(str(i), terms=False) for i in range(5)])
        with patch.object(main, "hybrid_search", return_value=rows), patch.object(ask, "local_chat") as chat:
            result = main.ask_mindvault(main.AskQuestion(question="How long does the red timer run?"))
        chat.assert_not_called()
        self.assertEqual(result["sources"], [])
        self.assertEqual(result["answer"], ask.NO_EVIDENCE)
        self.assertEqual(len(result["visual_matches"]), 3)
        preview = result["visual_matches"][0]
        self.assertEqual(set(preview), {"id", "original_name", "title", "visual_match"})
        self.assertEqual(preview["visual_match"]["method"], "similarity")

    def test_visual_match_can_retrieve_an_ocr_source_without_leaking_the_hint(self):
        row, = self.blend([], [candidate("timer", similar=False)])
        row["extracted_text"] = "Bake for 15 minutes."
        self.assertEqual(row["visual_match"]["method"], "terms")
        with patch.object(main, "hybrid_search", return_value=[row]), \
             patch.object(ask, "local_chat", side_effect=[
                 json.dumps({"items": [row["extracted_text"]]}), 'ANSWER=15 minutes',
             ]) as chat:
            reply = main.ask_mindvault(main.AskQuestion(question="How long should I bake?"))
        self.assertEqual(reply["sources"][0]["excerpt"], row["extracted_text"])
        self.assertNotIn("visual_matches", reply)
        for generated in ("45 minutes", "kitchen", "Dessert"):
            self.assertNotIn(generated, str(chat.call_args_list) + json.dumps(reply))
