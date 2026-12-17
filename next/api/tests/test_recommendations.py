from datetime import datetime, timedelta, timezone
import unittest
import uuid
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from app import main
from app.recommendations import preference_effect, rank_suggestions
from app.topic_search import recommendations_for_goal, related_items, topic_search


NOW = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
GOAL = {"id": "goal", "name": "Customer discovery", "intent": ""}
EXAMPLE = "Interview customers about approval gates before proposing an agent prototype."


def capture(key, text, score=None, **changes):
    return {
        "id": key, "title": key, "original_name": key + ".png", "extracted_text": text,
        "goal_id": None, "goal_linked_at": None, "direct": score,
        "imported_at": NOW - timedelta(days=2), "rating": None, "snoozed_until": None,
        "first_shown_at": None, "last_shown_at": None, **changes,
    }


def suggestions(rows, edges=None, goal=GOAL, now=NOW):
    return rank_suggestions(goal, rows, edges or {}, now)["items"]


class RecommendationTests(unittest.TestCase):
    def test_learning_from_outcomes_reorders_only_relevant_items(self):
        a = capture("a", "Customer discovery through careful interviews.", .65)
        b = capture("b", "Customer discovery through focused experiments.", .645)
        seed = capture("seed", "Approval workflow and status updates.", .2, outcome_signal="worked")
        unrelated = capture("unrelated", "Bake the sourdough loaf for an hour.", .1)
        rows = [a, b, seed, unrelated]
        edges = {"b": {"seed": .95}, "unrelated": {"seed": .995}}
        cards = suggestions(rows, edges)
        self.assertEqual([item["id"] for item in cards], ["b", "a"])
        self.assertEqual(cards[0]["influence"]["signal"], "worked")
        seed["outcome_signal"] = "didnt_work"
        self.assertEqual([item["id"] for item in suggestions(rows, edges)], ["a", "b"])

    def test_distinct_linked_example_returns_supporting_passage_even_offline(self):
        linked = capture("seed", EXAMPLE, goal_id="goal")
        related = capture("discovery", "Unrelated heading. " * 80 +
                          "Prototype approval gates help customers scope an agent rollout.")
        other = capture("assigned", "Customer discovery interviews for the new plan.", .91, goal_id="another")
        repeat = capture("repeat", EXAMPLE + " 8:42", .95)
        card, = suggestions([linked, repeat, related, other])
        self.assertEqual(card["id"], "discovery")
        self.assertEqual(card["example"]["id"], "seed")
        self.assertIn("approval gates", card["excerpt"])
        self.assertIn(card["excerpt"], related["extracted_text"])
        self.assertTrue(all(term in card["excerpt"].lower() for term in card["terms"]))

    def test_no_filler_and_no_keyword_only_distractor(self):
        distractor = capture("announcement", "Our customer giveaway closes this Friday.", .54)
        noise = capture("noise", "1 ! / 2", .93)
        self.assertEqual(suggestions([distractor, noise]), [])
        self.assertEqual(suggestions([]), [])
        self.assertEqual(suggestions([capture("no", "Track the price of coffee beans.", .25)]), [])

    def test_single_subject_offline_requires_more_than_one_incidental_mention(self):
        guide = capture("guide", "Sourdough starters need feeding. Follow this sourdough baking plan.")
        distractor = capture("menu", "Lunch choices include soup and sourdough bread.")
        card, = suggestions([guide, distractor], goal=dict(GOAL, intent="Sourdough"))
        self.assertEqual(card["id"], "guide")
        self.assertEqual(card["terms"], ["sourdough"])

    def test_semantic_match_with_no_exact_words_and_no_promoting_runner_up(self):
        plants = capture("plants", "Root cuttings in water below a leaf node.", .61)
        rows = [plants, capture("agenda", "Agenda for the next club meeting.", .58),
                capture("schedule", "Exercise in the morning before breakfast.", .35)]
        goal = dict(GOAL, name="Gardening skills")
        card, = suggestions(rows, goal=goal)
        self.assertEqual(card["id"], "plants")
        plants["rating"] = "off_topic"
        self.assertEqual(suggestions(rows, goal=goal), [])

    def test_focus_limits_a_broad_goal_and_older_links(self):
        goal = dict(GOAL, intent="Orchard pruning")
        old = capture("old", EXAMPLE, .3, goal_id="goal", imported_at=NOW - timedelta(days=30))
        ignored = capture("other", "Customer discovery training materials for volunteers.", .36)
        focus = capture("focus", "Orchard pruning requires clean sharp shears.")
        cards = suggestions([old, ignored, focus], {"other": {"old": .89}}, goal)
        self.assertEqual([card["id"] for card in cards], ["focus"])

    def test_one_older_link_reserved_and_newly_linked_original_excluded(self):
        old = NOW - timedelta(days=25)
        rows = [capture(str(i), text, .8 - .01 * i) for i, text in enumerate([
            "Customer discovery starts by asking questions.", "A customer discovery interview guide.",
            "Customer discovery notes about feedback.",
        ])]
        rows += [capture("old", EXAMPLE, .51, goal_id="goal", imported_at=old),
                 capture("older", "Agree on concrete deployment milestones.", .47, goal_id="goal", imported_at=old),
                 capture("recent", "Schedule the first interview with a stakeholder.", .9, goal_id="goal",
                         imported_at=old, goal_linked_at=NOW)]
        cards = suggestions(rows)
        self.assertEqual(len(cards), 3)
        self.assertEqual([card["id"] for card in cards if card["revisit"]], ["old"])
        self.assertEqual(cards[-1]["saved_days"], 25)
        self.assertTrue(cards[-1]["linked"])

    def test_shown_card_is_stable_then_rests_and_snooze_expires(self):
        row = capture("sample", "Customer discovery requires careful listening.", .67,
                      first_shown_at=NOW, last_shown_at=NOW)
        self.assertFalse(suggestions([row])[0]["revisit"])
        self.assertEqual(suggestions([row], now=NOW + timedelta(hours=25)), [])
        week = NOW + timedelta(days=7)
        self.assertTrue(suggestions([row], now=week)[0]["revisit"])
        row["snoozed_until"] = week + timedelta(hours=1)
        result = rank_suggestions(GOAL, [row], {}, week)
        self.assertEqual(result["items"], [])
        self.assertEqual(result["paused_until"], row["snoozed_until"])
        self.assertTrue(suggestions([row], now=row["snoozed_until"])[0]["revisit"])

    def test_feedback_moves_only_eligible_neighbors_and_undo_restores_order(self):
        a = capture("a", "Customer discovery through careful interviews.", .65)
        b = capture("b", "Customer discovery through focused experiments.", .63)
        example = capture("rated", EXAMPLE, .66, goal_id="goal")
        irrelevant = capture("weak", "Water indoor plants once per week.", .2)
        edges = {"b": {"rated": .79}, "weak": {"rated": .79}}

        def order():
            return [card["id"] for card in suggestions([a, b, example, irrelevant], edges)]

        self.assertEqual(order(), ["a", "b"])
        example["rating"] = "useful"
        self.assertEqual(order(), ["b", "a"])
        example["rating"] = None
        self.assertEqual(order(), ["a", "b"])
        a["direct"] = .61
        example["rating"] = "off_topic"
        self.assertEqual(order(), ["a", "b"])
        example["rating"] = None
        example["snoozed_until"] = NOW + timedelta(days=1)
        self.assertEqual(order(), ["b", "a"])

    def test_duplicate_cannot_replace_a_rated_or_snoozed_original(self):
        original = capture("original", EXAMPLE, .85, rating="useful")
        duplicate = capture("copy", EXAMPLE + " Speaker two", .86)
        rows = [original, duplicate]
        card, = suggestions(rows, {"copy": {"original": .98}})
        self.assertEqual(card["id"], "original")
        self.assertEqual(card["rating"], "useful")
        original["snoozed_until"] = NOW + timedelta(days=7)
        self.assertEqual(suggestions(rows), [])
        original.update(snoozed_until=None, rating="off_topic")
        self.assertEqual(suggestions(rows), [])

    def test_stale_link_does_not_move_screenshot_between_goals(self):
        connection = MagicMock()
        connection.execute.return_value.fetchone.return_value = {"goal_id": uuid.uuid4()}
        with patch.object(main, "connect") as connect:
            connect.return_value.__enter__.return_value = connection
            with self.assertRaises(HTTPException) as failure:
                main.record_recommendation(uuid.uuid4(), uuid.uuid4(), main.RecommendationAction(action="link"))
        self.assertEqual(failure.exception.status_code, 409)
        self.assertEqual(connection.execute.call_count, 1)

    def test_explicit_votes_take_priority_over_opens_with_bounded_effects(self):
        opened = {"frequent": "opened"}
        self.assertEqual(preference_effect({"frequent": .62}, opened), (0, None))
        self.assertEqual(preference_effect({"frequent": .99}, opened), (.01, "frequent"))
        scores = {"frequent": .99, "voted": .9}
        self.assertEqual(preference_effect(scores, {**opened, "voted": "applied"}), (.06, "voted"))
        self.assertEqual(preference_effect(scores, {**opened, "voted": "off_topic"}), (-.06, "voted"))
        # Opposing choices cancel each other. Implicit behavior cannot break the tie.
        scores["liked"] = .9
        self.assertEqual(preference_effect(scores, {**opened, "voted": "off_topic", "liked": "useful"})[0], 0)

    def test_repeated_opens_only_reorder_eligible_suggestions_and_can_be_cleared(self):
        a = capture("a", "Customer discovery through careful interviews.", .65)
        b = capture("b", "Customer discovery through focused experiments.", .645)
        seen = capture("seen", "Customer discovery buried in a broad guide.", .95,
                       goal_id="another", open_count=1)
        weak = capture("weak", "Cut flowers on a sunny day.", .3)
        edges = {"b": {"seen": .96}, "weak": {"seen": .99}}
        rows = [a, b, seen, weak]
        self.assertEqual([c["id"] for c in suggestions(rows, edges)], ["a", "b"])
        seen["open_count"] = 2
        result = rank_suggestions(GOAL, rows, edges, NOW)
        self.assertEqual([c["id"] for c in result["items"]], ["b", "a"])
        self.assertEqual(result["items"][0]["influence"],
                         {"source": {"id": "seen", "title": "seen"}, "signal": "opened", "direction": "higher"})
        self.assertIsNone(result["history"][0]["rating"])
        self.assertEqual(result["history"][0]["open_count"], 2)
        seen["open_count"] = 0
        self.assertEqual([c["id"] for c in suggestions(rows, edges)], ["a", "b"])

    def test_applied_hides_suggestion_while_promoting_relevant_neighbors_until_undo(self):
        a = capture("a", "Customer discovery through careful interviews.", .65)
        b = capture("b", "Customer discovery through focused experiments.", .63)
        applied = capture("applied", "Customer discovery through workflow mapping.", .71, applied_at=NOW)
        edges = {"b": {"applied": .8}}
        result = rank_suggestions(GOAL, [a, b, applied], edges, NOW)
        self.assertEqual([c["id"] for c in result["items"]], ["b", "a"])
        self.assertEqual(result["items"][0]["influence"]["signal"], "applied")
        self.assertEqual(result["history"][0]["applied_at"], NOW)
        applied["rating"] = "off_topic"
        demoted = suggestions([a, b, applied], edges)
        self.assertEqual(demoted[-1]["influence"]["direction"], "lower")
        applied.update(rating=None, applied_at=None)
        self.assertEqual([c["id"] for c in suggestions([a, b, applied], edges)], ["applied", "a", "b"])

    def test_feedback_on_other_project_keeps_all_related_and_survives_reload(self):
        goal = {**GOAL, "kind": "goal"}
        row = capture("filed", "Customer discovery in a different project.", goal_id="other",
                      goal_name="Other", category="Work", tags=[], why_saved="", representative="filed",
                      open_count=2, rating="off_topic", snoozed_until=NOW + timedelta(days=7), applied_at=NOW)
        cards = related_items(goal, [row], {}, [])
        with patch("app.topic_search.load_topic", return_value=([row], cards, {}, NOW)):
            feed = recommendations_for_goal(goal)
            library, = topic_search(goal)
        self.assertEqual(feed["items"], [])
        self.assertEqual(feed["related"], [library["topic_match"]])
        match = library["topic_match"]
        self.assertEqual(match["goal"], {"id": "goal", "name": GOAL["name"], "kind": "goal"})
        self.assertFalse(match["linked"])
        self.assertEqual(match["goal_name"], "Other")
        for field in ("rating", "applied_at", "snoozed_until"):
            self.assertEqual(feed["history"][0][field], row[field])
            self.assertEqual(match[field], row[field])
        self.assertNotIn("open_count", library)

    def test_elsewhere_actions_update_only_selected_goal_and_reject_stale_unlink(self):
        goal_id, item_id = uuid.uuid4(), uuid.uuid4()
        db = MagicMock()
        db.execute.return_value.fetchone.return_value = {"goal_id": uuid.uuid4()}
        with patch.object(main, "connect") as connect:
            connect.return_value.__enter__.return_value = db
            for action in ("useful", "off_topic", "clear_rating", "applied", "clear_applied",
                           "snooze", "unsnooze", "clear_opens"):
                db.reset_mock()
                reply = main.record_recommendation(goal_id, item_id, main.RecommendationAction(action=action))
                self.assertTrue(reply["ok"])
                query, params = db.execute.call_args_list[1].args
                self.assertIn("goal_recommendations", query)
                self.assertEqual(params[:2], (goal_id, item_id))
            db.reset_mock()
            with self.assertRaises(HTTPException) as failure:
                main.record_recommendation(goal_id, item_id, main.RecommendationAction(action="unlink"))
            self.assertEqual(failure.exception.status_code, 409)
            self.assertEqual(db.execute.call_count, 1)
