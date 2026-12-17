"""Small, invented examples that exercise the public suggestion list."""

from datetime import datetime, timedelta, timezone
import unittest

from app.recommendations import rank_suggestions


NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
GOAL = {"id": "meal", "name": "Meal planning", "intent": ""}


def screenshot(key, text, match, **state):
    return {
        "id": key, "original_name": key + ".png", "title": key,
        "extracted_text": text, "imported_at": NOW, "direct": match,
        "goal_id": None, "goal_linked_at": None, "rating": None,
        "snoozed_until": None, "first_shown_at": None, "last_shown_at": None,
        **state,
    }


class RecommendationQualityTests(unittest.TestCase):
    def setUp(self):
        self.items = [
            screenshot("menu", "Meal planning for a week of school lunches.", .65),
            screenshot("rice", "Meal planning with rice and fresh vegetables.", .63),
            screenshot("bike", "Oil the bicycle chain every few months.", .1),
        ]

    def ranked(self, example):
        edges = {"rice": {"example": .77}, "bike": {"example": .21}}
        cards = rank_suggestions(GOAL, [*self.items, example], edges, NOW)["items"]
        return [card["id"] for card in cards]

    def test_feedback_affects_relevant_items_with_or_without_a_goal_link(self):
        for linked in (True, False):
            with self.subTest(linked=linked):
                example = screenshot("example", "Steam broccoli in a covered pan.", .4,
                                     goal_id="meal" if linked else None,
                                     snoozed_until=None if linked else NOW + timedelta(days=1))
                self.assertEqual(self.ranked(example), ["menu", "rice"])
                example["rating"] = "useful"
                self.assertEqual(self.ranked(example), ["rice", "menu"])

    def test_other_project_cannot_supply_a_suggestion(self):
        other = screenshot("example", "Meal planning for a dinner party.", .95,
                           goal_id="event", rating="off_topic")
        self.assertEqual(self.ranked(other), ["menu", "rice"])

    def test_a_recently_linked_example_is_ineligible_even_if_it_is_the_only_item(self):
        self.items.clear()
        example = screenshot("example", "Meal planning with seasonal fruit.", .95,
                             goal_id="meal", goal_linked_at=NOW)
        self.assertEqual(self.ranked(example), [])
