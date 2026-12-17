"""Category matching rules and write protections, independent of local models."""

import unittest
import uuid
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from app import category_matching as matching, main


def category(name="Gardening", keywords=("pruning", "cuttings"), description=""):
    return matching.prepare({"name": name, "description": description, "keywords": keywords})


def matches(text, categories=None, scores=None, rejected=(), **metadata):
    row = {"title": "", "extracted_text": text, "tags": [], "why_saved": "", **metadata}
    return matching.rank(row, categories or [category()], scores or {}, rejected)


class CategoryMatchingTests(unittest.TestCase):
    def test_whole_words_plural_forms_and_repetition(self):
        food = category("Meals", ["recipe", "ingredient"])
        [match] = matches("Recipes with three ingredients", [food])
        self.assertEqual(match["confidence"], "strong")
        self.assertEqual(matches("Unrelated recollections", [food]), [])
        self.assertEqual(matches("pruning pruning pruning")[0]["confidence"], "possible")
        self.assertEqual(matches("thecuttingsboard"), [])
        self.assertEqual(list(matching.tokens("movies, series, berries, stories")), ["movie", "series", "berry", "story"])

    def test_custom_category_and_description_need_no_keywords(self):
        movies = category("Movies & Shows", [], "Streaming films and documentaries")
        self.assertEqual(matches("Movie and show suggestions", [movies])[0]["confidence"], "strong")
        self.assertEqual(matches("Films on streaming platforms", [movies])[0]["confidence"], "possible")
        self.assertEqual(matches("quiet afternoon", [movies]), [])

    def test_visual_context_can_support_an_independent_match(self):
        visual = {"description": "A plant care guide about pruning", "topics": ["garden"],
                  "titles": ["Made-up title"]}
        scores = {"Gardening": {"similarity": .59, "visual_profile": .64, "visual_positive": .69}}
        [match] = matches("A guide", scores=scores, visual_context=visual)
        self.assertEqual(match["confidence"], "strong")
        self.assertIn("Visual context · pruning", match["reasons"])
        scores["Gardening"]["visual_negative"] = .67
        self.assertEqual(matches("A guide", scores=scores, visual_context=visual)[0]["confidence"], "possible")
        self.assertFalse(matches("A guide", scores=scores, rejected=["Gardening"], visual_context=visual))

    def test_visual_only_or_repeated_keyword_cannot_auto_file(self):
        visual = {"description": "Pruning and cuttings", "topics": ["plants"], "titles": ["London"]}
        signals = {"Gardening": {"visual_profile": .82, "visual_positive": .86}}
        self.assertEqual(matches("", scores=signals, visual_context=visual)[0]["confidence"], "possible")
        self.assertFalse(matches("", [category("London", [])], visual_context=visual))
        visual["description"] = "Pruning"
        self.assertEqual(matches("Pruning", scores={"Gardening": {"visual_profile": .80}},
                                 visual_context=visual)[0]["confidence"], "possible")

    def test_confirmation_in_both_modalities_and_close_competitor(self):
        signals = {"Gardening": {"positive": .66, "visual_positive": .79}}
        self.assertEqual(matches("evergreen", scores=signals)[0]["confidence"], "strong")
        signals["Outdoors"] = signals["Gardening"]
        both = matches("evergreen", [category(), category("Outdoors")], signals)
        self.assertTrue(all(m["confidence"] == "possible" for m in both))

    def test_keywords_can_be_phrases_and_do_not_cross_fields(self):
        gardening = category(keywords=["seed starting"])
        self.assertTrue(matches("Seed-starting basics", [gardening]))
        self.assertFalse(matches("starting", [gardening], title="Seed"))

    def test_title_tags_notes_and_ocr_do_not_need_goal_context(self):
        for field, value in (("why_saved", "pruning"), ("tags", ["pruning"]), ("title", "pruning")):
            with self.subTest(field=field):
                self.assertEqual(matches("Growing from cuttings", **{field: value})[0]["confidence"], "strong")

    def test_uncertain_matches_do_not_become_automatic_assignments(self):
        categories = [category("Garden"), category("Plant care")]
        result = matches("Pruning cuttings", categories)
        self.assertEqual([item["confidence"] for item in result], ["possible", "possible"])
        self.assertEqual([item["primary"] for item in result], [True, False])
        self.assertIn("nearly as close", result[0]["reasons"][-1])

    def test_one_keyword_cannot_corroborate_itself_through_profile_similarity(self):
        birding = category("Birding", ["binoculars", "kestrel"])
        scores = {"Birding": {"similarity": .67}}
        [incidental] = matches("A single pair of binoculars on a chair", [birding], scores)
        self.assertEqual(incidental["confidence"], "possible")
        [supported] = matches("I spotted a kestrel through my binoculars", [birding], scores)
        self.assertEqual(supported["confidence"], "strong")

    def test_confirmation_gives_evidence_and_rejection_blocks_or_downranks(self):
        self.assertEqual(matches("No relevant wording here"), [])
        def with_evidence(**signals):
            return matches("No relevant wording here", scores={"Gardening": signals})
        self.assertEqual(with_evidence(positive=.62)[0]["confidence"], "possible")
        self.assertEqual(with_evidence(positive=.84, similarity=.63)[0]["confidence"], "strong")
        self.assertEqual(with_evidence(positive=.64, negative=.9), [])
        self.assertEqual(matches("pruning cuttings", rejected=["Gardening"]), [])
        result = matches("pruning cuttings", scores={"Gardening": {"negative": .7}})
        self.assertEqual(result[0]["confidence"], "possible")

    def test_categories_with_the_same_name_use_only_their_saved_rules(self):
        modified = category("Food & Recipes", ["salad"])
        cleared = category("Food & Recipes", [])
        self.assertTrue(matches("A salad", [modified]))
        self.assertEqual(matches("A salad", [cleared]), [])
        self.assertEqual(matches("Cook dinner", [modified]), [])

    def test_external_model_url_does_not_receive_category_information(self):
        with patch.object(matching, "OLLAMA_BASE_URL", "https://example.org"), patch.object(matching, "embed") as embed:
            self.assertIsNone(matching.profile_vector("Gardening", "private", ["private"]))
            embed.assert_not_called()


class CategoryWriteTests(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.db.__enter__.return_value = self.db
        self.enterContext(patch.object(main, "connect", return_value=self.db))
        self.asset = uuid.uuid4()

    def test_custom_categories_default_on_and_allow_explicit_opt_out(self):
        self.db.execute.return_value.fetchone.return_value = None
        for args, expected in (({}, True), ({"auto_assign": False}, False)):
            with patch.object(main, "profile_vector", return_value=None), patch.object(main, "category_report"):
                main.create_category(main.CreateCategory(name="Birding", **args))
            self.assertEqual(self.db.execute.call_args.args[1][4], expected)

    def test_edit_preserves_omitted_settings_and_duplicate_creation_does_not_enable(self):
        self.db.execute.return_value.fetchone.return_value = {
            "name": "Pastimes", "automatic": False, "keywords": ["chess"], "description": "Board games",
        }
        with patch.object(main, "profile_vector") as vector, patch.object(main, "category_report"):
            main.edit_category(main.CreateCategory(name="pastimes"))
            args = self.db.execute.call_args.args[1]
            self.assertEqual(args[:3], ("Pastimes", "Board games", ["chess"]))
            self.assertFalse(args[4])
            self.db.reset_mock()
            self.assertFalse(main.create_category(main.CreateCategory(name="Pastimes"))["created"])
            self.assertFalse(any("INSERT INTO categories" in c.args[0] for c in self.db.execute.call_args_list))
            vector.assert_not_called()

    def test_existing_manual_choice_including_unsorted_is_preserved(self):
        for state in ("confirmed", "category_confirmed"):
            for name in ("Gardening", "Unsorted"):
                self.db.execute.return_value.fetchone.return_value = {"category": name, "review_status": state}
                with patch.object(matching, "category_report") as scan:
                    self.assertEqual(matching.auto_assign_new(self.db, self.asset), name)
                    scan.assert_not_called()

    def test_stale_or_non_strong_bulk_choice_is_rechecked(self):
        selected = {"id": str(self.asset), "category": "Gardening", "current": "Unsorted"}
        request = main.CategoryReview(action="accept_strong", items=[selected])
        for options in ([], [{**selected, "confidence": "possible"}],
                        [{**selected, "confidence": "strong", "current": "New category"}]):
            with patch.object(matching, "category_report", return_value={"matches": options}):
                with self.assertRaises(HTTPException) as error:
                    main.review_category_matches(request)
                self.assertEqual(error.exception.status_code, 409)
        self.assertFalse(any("UPDATE screenshots" in c.args[0] for c in self.db.execute.call_args_list))

    def test_ocr_retry_does_not_erase_a_confirmed_category(self):
        db = self.db
        db.execute.return_value.fetchone.side_effect = [
            {"stored_name": "a.png", "extracted_text": "", "why_saved": ""},
            {"why_saved": ""}, {"category": "Gardening", "review_status": "confirmed"}]
        with patch.object(main, "extract_text_with_status", return_value=("Netflix movie", "Text extracted")), \
             patch.object(main, "save_embedding"):
            response = main.retry_ocr(self.asset)
        self.assertEqual(response["category"], "Gardening")
        update = db.execute.call_args_list[1].args[0]
        self.assertNotIn("category", update)
        self.assertNotIn("review_status", update)

    def test_editor_rejects_stale_category_and_unreview_requests(self):
        self.db.execute.return_value.fetchone.return_value = {"category": "Gardening", "review_status": "confirmed"}
        for change in ({"original_category": "Unsorted"}, {"find_categories": True}):
            with self.assertRaises(HTTPException) as error:
                main.update_screenshot(self.asset, main.UpdateScreenshot(
                    category="Gardening", extracted_text="new text", **change))
            self.assertEqual(error.exception.status_code, 409)

    def test_invalid_names_and_overlong_terms_rejected_before_embedding(self):
        for data in ({"name": "  "}, {"name": "ALL"}, {"name": "unsorted"},
                     {"name": "Gardening", "keywords": ["a" * 61]}):
            with self.assertRaises(HTTPException) as error:
                main.create_category(main.CreateCategory(**data))
            self.assertEqual(error.exception.status_code, 422)
        self.db.execute.assert_not_called()
