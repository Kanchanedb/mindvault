import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from app import briefing


NOW = datetime(2026, 12, 15, 15, tzinfo=timezone.utc)
WEEK = timedelta(days=7)
GOAL = {"id": "leadership", "name": "FDE leadership", "intent": ""}
DISCOVERY = "Ask about a recent workflow failure during a customer conversation."
ROLLOUT = "A deployment checklist for customer rollout and workflow evaluation."
PRUNING = "Prune apple trees before spring buds emerge in the orchard."


def capture(key, text, days=1, **overrides):
    return {
        "id": key, "title": "", "original_name": f"{key}.png", "extracted_text": text,
        "imported_at": NOW - timedelta(days=days), "last_opened_at": None, "open_count": 0,
        "goal_id": None, "goal_linked_at": None, "rating": None, "applied_at": None,
        "snoozed_until": None, "last_shown_at": None, "goal_shown_at": None,
        "goal_snoozed_until": None, **overrides,
    }


def link(left, right, score):
    return {"source": left, "target": right, "similarity": score}


def picks(rows, pairs=(), goals=(), now=NOW):
    return briefing.choose_items(briefing._documents(rows), {g["id"]: g for g in goals}, pairs, now)


def card(pick, rows, goals=()):
    return briefing._card(pick, briefing._documents(rows), {g["id"]: g for g in goals}, NOW)


class DailyBriefingTests(unittest.TestCase):
    def test_optional_outcome_can_change_priority_without_hiding_or_admitting_items(self):
        rows = [capture("a", PRUNING, 16), capture("b", ROLLOUT, 15),
                capture("source", DISCOVERY, outcome_signal="worked")]
        pairs = [link("source", "b", .81)]
        self.assertEqual(picks(rows, pairs)[0]["screenshot_id"], "b")
        rows[-1]["outcome_signal"] = "didnt_work"
        self.assertEqual(picks(rows, pairs)[0]["screenshot_id"], "a")
        rows[0]["rating"] = "off_topic"
        self.assertEqual(picks(rows, pairs)[0]["screenshot_id"], "b")

    def test_older_unannotated_screenshot_qualifies_without_vectors(self):
        rows = [capture("old", PRUNING, 16), capture("empty", "", 50),
                capture("opened", ROLLOUT, 30, last_opened_at=NOW - timedelta(days=3)),
                capture("new", DISCOVERY)]
        [choice] = picks(rows)
        self.assertEqual(choice["kind"], "revisit")
        entry = card(choice, rows)
        self.assertEqual(entry["id"], "old")
        self.assertIn("16 days", entry["reason"])
        self.assertIn(entry["excerpt"], PRUNING)
        self.assertFalse(entry["shown"])

    def test_no_artificial_filler_for_empty_or_recent_library(self):
        self.assertEqual(picks([]), [])
        rows = [capture("one", PRUNING), capture("two", DISCOVERY)]
        self.assertEqual(picks(rows, [link("one", "two", .65)]), [])
        self.assertEqual(picks(rows, [link("one", "two", float("nan"))]), [])

    def test_seven_day_cooldown_and_goal_timing_apply_to_new_selection(self):
        for field in ("last_shown_at", "goal_shown_at", "last_opened_at", "goal_linked_at"):
            with self.subTest(field=field):
                row = capture("one", PRUNING, 25, **{field: NOW})
                self.assertEqual(picks([row], now=NOW + WEEK - timedelta(seconds=1)), [])
                self.assertEqual(len(picks([row], now=NOW + WEEK)), 1)
        for field in ("snoozed_until", "goal_snoozed_until"):
            row = capture("pause", DISCOVERY, 25, **{field: NOW + WEEK})
            self.assertEqual(picks([row]), [])
            self.assertEqual(len(picks([row], now=NOW + WEEK)), 1)

    def test_exact_goal_or_focus_can_match_without_preexisting_links(self):
        row = capture("one", "An FDE starts every customer meeting with a discovery question.")
        [item] = picks([row], goals=[GOAL])
        self.assertEqual(item["goal_id"], GOAL["id"])
        self.assertIn("FDE leadership", card(item, [row], [GOAL])["reason"])
        orchard = {**GOAL, "intent": "Prune apple trees in spring"}
        self.assertEqual(picks([row], goals=[orchard]), [])
        [item] = picks([capture("apple", PRUNING)], goals=[orchard])
        self.assertEqual(item["kind"], "goal")

    def test_goal_feedback_blocks_only_that_goal_even_after_pinning(self):
        row = capture("first", "FDE leadership training for new hires in customer support")
        [pinned] = picks([row], goals=[GOAL])
        row["excluded_goals"] = [GOAL["id"]]
        self.assertIsNone(card(pinned, [row], [GOAL]))
        self.assertEqual(picks([row], goals=[GOAL]), [])
        other = dict(GOAL, id="training", name="Customer support")
        [new] = picks([row], goals=[GOAL, other])
        self.assertEqual(new["goal_id"], "training")

    def test_goal_linked_example_supports_a_different_unfiled_screenshot(self):
        rows = [capture("start", DISCOVERY, goal_id=GOAL["id"], goal_linked_at=NOW),
                capture("rollout", ROLLOUT)]
        [item] = picks(rows, [link("rollout", "start", .59)], [GOAL])
        self.assertEqual(picks(rows, [link("rollout", "start", .56)], [GOAL]), [])
        self.assertEqual(picks([capture("a", DISCOVERY), capture("b", ROLLOUT)], [link("a", "b", .59)]), [])
        self.assertEqual(item["kind"], "goal")
        self.assertEqual(item["screenshot_id"], "rollout")
        entry = card(item, rows, [GOAL])
        self.assertEqual(entry["related"]["id"], "start")
        self.assertIn(entry["related"]["excerpt"], DISCOVERY)
        self.assertIsNone(card(item, rows))
        rows[0]["snoozed_until"] = NOW + WEEK
        self.assertIsNone(card(item, rows, [GOAL]))

    def test_each_kind_has_own_evidence_and_never_repeats_an_original(self):
        rows = [capture("old", PRUNING, 14), capture("copy", PRUNING, 8),
                capture("goal", "Review FDE organizational practices and metrics."),
                capture("one", DISCOVERY, 3), capture("two", ROLLOUT)]
        links = [link("copy", "old", .94), link("one", "two", .72)]
        choices = picks(rows, links, [GOAL])
        self.assertEqual(choices, picks(rows[::-1], links[::-1], [GOAL]))
        self.assertEqual([c["kind"] for c in choices], ["revisit", "goal", "connection"])
        [old, goal, pair] = choices
        self.assertEqual(old["screenshot_id"], "old")
        self.assertEqual(goal["screenshot_id"], "goal")
        entry = card(pair, rows, [GOAL])
        self.assertEqual(entry["id"], "one")
        self.assertEqual(entry["related"]["id"], "two")
        self.assertIn("workflow", entry["reason"])
        self.assertIsNone(card(pair, rows[:-1], [GOAL]))

    def test_duplicates_do_not_bypass_feedback_or_snooze(self):
        for choice in ({"applied_at": NOW}, {"rating": "off_topic"}, {"snoozed_until": NOW + WEEK}):
            rows = [capture("one", PRUNING, 20, **choice), capture("copy", PRUNING, 11)]
            self.assertEqual(picks(rows, [link("one", "copy", .99)]), [])
            self.assertEqual([r["id"] for r in briefing._history(rows, NOW)], ["one"])
        self.assertEqual(briefing._history([capture("past", PRUNING, snoozed_until=NOW)], NOW), [])

    def test_global_learning_uses_recurring_opens_more_weakly_than_explicit_feedback(self):
        rows = [capture("a", PRUNING, 16), capture("b", ROLLOUT, 15), capture("source", DISCOVERY)]
        pairs = [link("source", "b", .81)]

        def revisit():
            return picks(rows, pairs)[0]["screenshot_id"]

        self.assertEqual(revisit(), "a")
        rows[2]["open_count"] = 2
        self.assertEqual(revisit(), "b")
        rows[2]["rating"] = "off_topic"
        self.assertEqual(revisit(), "a")
        rows[0]["imported_at"] = NOW - timedelta(days=28)
        rows[2]["rating"] = None
        self.assertEqual(revisit(), "a")
        rows[2]["rating"] = "useful"
        self.assertEqual(revisit(), "b")

    def test_pinned_card_stays_visible_today_but_feedback_is_immediate(self):
        row = capture("old", PRUNING, 30)
        [choice] = picks([row])
        row["last_shown_at"] = NOW
        self.assertTrue(card(choice, [row])["shown"])
        row["applied_at"] = NOW
        self.assertIsNone(card(choice, [row]))
        row["applied_at"] = None
        row["rating"] = "off_topic"
        self.assertIsNone(card(choice, [row]))
        row["rating"] = None
        self.assertEqual(card(choice, [row])["id"], "old")

    def test_first_request_saves_only_selection_and_restart_reuses_it(self):
        row = capture("first", PRUNING, 21)
        stored = []
        db = MagicMock()
        db.__enter__.return_value = db

        def execute(statement, params=None):
            if "clock_timestamp()" in statement:
                return MagicMock(**{"fetchone.return_value": {"current_time": NOW}})
            if "knowledge_actions" in statement:
                return MagicMock(**{"fetchall.return_value": []})
            if "FROM screenshots s" in statement:
                return MagicMock(**{"fetchall.return_value": [row]})
            if "FROM goals" in statement:
                return []
            if "SELECT b.screenshot_id" in statement:
                return MagicMock(**{"fetchall.return_value": list(stored)})
            if "INSERT INTO daily_briefing_items" in statement:
                day, position, key, kind, related, goal = params
                self.assertEqual(day, NOW.astimezone().date())
                stored.append({"kind": kind, "screenshot_id": key, "related_id": related, "goal_id": goal})

        db.execute.side_effect = execute
        with patch.object(briefing, "connect", return_value=db), \
             patch.object(briefing, "choose_items", wraps=briefing.choose_items) as select:
            first = briefing.daily_briefing()
            row["last_shown_at"] = NOW
            second = briefing.daily_briefing()
        select.assert_called_once()
        self.assertEqual(first["items"][0]["id"], second["items"][0]["id"])
        self.assertTrue(second["items"][0]["shown"])
        self.assertEqual(len(stored), 1)
        self.assertEqual(first["next_day"].date(), first["date"] + timedelta(days=1))
        self.assertFalse(any("INSERT INTO screenshot_activity" in call.args[0] for call in db.execute.call_args_list))
