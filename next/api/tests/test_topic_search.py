import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from app import main
from app.topic_search import find_topic, recommendations_for_goal, related_items, screenshot_query, topic_search


NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
GOAL = {"id": str(uuid.uuid4()), "name": "FDE leadership", "kind": "goal", "intent": ""}


def capture(key, text, **changes):
    return {
        "id": key, "original_name": key + ".png", "extracted_text": text, "indexed": True,
        "title": "", "tags": [], "why_saved": "", "category": "Unsorted", "direct": None,
        "goal_id": None, "goal_name": None, "representative": key, "rating": None,
        "goal_linked_at": None, "snoozed_until": None, "first_shown_at": None,
        "last_shown_at": None, "imported_at": NOW - timedelta(days=2), **changes,
    }


def graph(*pairs):
    edges = {}
    for left, right, score in pairs:
        edges.setdefault(left, {})[right] = score
        edges.setdefault(right, {})[left] = score
    return edges


class TopicSearchTests(unittest.TestCase):
    def test_ask_browse_request_links_to_full_search_without_claiming_citations(self):
        for query in ("Show me all screenshots related to FDE", "Which screenshots are about the topic FDE?",
                      "List all my FDE screenshots", "Can you please show me screenshots on FDE?"):
            self.assertEqual(screenshot_query(query), "FDE")
        with (patch.object(main, "list_asset_page", return_value={"total_count": 31}) as page,
              patch.object(main, "hybrid_search") as ask):
            reply = main.ask_mindvault(main.AskQuestion(question="Show me FDE screenshots."))
        page.assert_called_once_with(q="FDE", sort_by="relevance")
        ask.assert_not_called()
        self.assertEqual(reply["library_search"], {"query": "FDE", "count": 31})
        self.assertEqual(reply["sources"], [])

    def test_ask_fact_questions_keep_evidence_checks(self):
        for query in ("What is FDE according to my screenshots?", "List the roles in my screenshots",
                      "What recipes did I save?", "What is the first FDE discovery step?"):
            self.assertIsNone(screenshot_query(query))

    def test_acronym_full_name_and_goal_have_the_same_scope(self):
        for query in ("fde", "F.D.E.", "FDE leadership", "Forward-deployed engineers",
                      "Forward Deployed Engineering"):
            self.assertEqual(find_topic(query, [GOAL]), GOAL)
        self.assertIsNone(find_topic("RECIPES", [GOAL]))
        self.assertIsNone(find_topic("leadership", [GOAL]))
        second = {**GOAL, "name": "FDE onboarding", "id": "different"}
        self.assertIsNone(find_topic("FDE", [GOAL, second])["id"])

    def test_no_goal_or_notes_needed_and_short_mentions_work_offline(self):
        subject = find_topic("fde", [])
        rows = [
            capture("short", "FDE", indexed=False),
            capture("expanded", "Forward-Deployed Engineer", indexed=False),
            capture("boundary", "NotAFDEword", indexed=False),
            capture("other", "", indexed=False, tags=["FDE"], goal_id="other", goal_name="Delivery"),
            capture("role", "Topics for F.D.E.s", indexed=False),
        ]
        cards = related_items(subject, rows, {}, [])
        self.assertEqual({card["id"] for card in cards}, {"short", "expanded", "other", "role"})
        self.assertFalse(any(c["linked"] for c in cards))
        self.assertTrue(all(c["kind"] == "direct" for c in cards))

    def test_ocr_alone_can_expand_past_three_and_keep_other_projects_and_copies(self):
        rows = [capture("seed", "FDE discovery and deployment planning for pilots")]
        rows.extend(capture(str(i), "Deployment planning for customers during rollout") for i in range(8))
        rows[1].update(goal_id="elsewhere", goal_name="Customer project")
        rows[2].update(snoozed_until=NOW + timedelta(days=3))
        rows[3].update(rating="off_topic")
        rows.append(capture("unrelated", "Travel plans and orchard equipment"))
        edges = graph(*[("seed", str(i), .59) for i in range(8)])
        cards = related_items(GOAL, rows, edges, [])
        self.assertEqual(len(cards), 9)
        self.assertEqual(cards[0]["id"], "seed")
        self.assertEqual(cards[1]["goal_name"], "Customer project")
        self.assertTrue(all(c["via"]["id"] == "seed" for c in cards[1:]))
        self.assertTrue(all(c["similarity"] == .59 for c in cards[1:]))
        self.assertFalse(any(c["linked"] for c in cards))

    def test_group_needs_two_distinct_supporting_captures_with_a_shared_term(self):
        rows = [
            capture("seed", "FDE design and agent evaluation"),
            capture("rollout", "Design and agent evaluation during deployment"),
            capture("one", "Agent permissions require approval gates"),
            capture("two", "Agent traces preserve last state"),
            capture("peer", "How to reload configuration"),
            capture("fringe", "Finance and marketing services"),
        ]
        edges = graph(("seed", "rollout", .59), ("one", "seed", .59), ("one", "rollout", .63),
                      ("two", "seed", .58), ("two", "rollout", .64), ("one", "peer", .65),
                      ("two", "peer", .59), ("one", "fringe", .65), ("two", "fringe", .54))
        groups = [{"members": ["one", "two", "peer", "fringe"], "title": "Permissions"}]
        cards = related_items(GOAL, rows, edges, groups)
        self.assertEqual(len(cards), 5)
        self.assertEqual(next(c for c in cards if c["id"] == "peer")["via"]["id"], "one")
        self.assertNotIn("fringe", {c["id"] for c in cards})
        rows[3]["representative"] = "one"
        self.assertEqual(len(related_items(GOAL, rows, edges, groups)), 2)
        rows[3].update(representative="two", extracted_text="Design details for a landing page")
        self.assertEqual(len(related_items(GOAL, rows, edges, groups)), 2)

    def test_group_cannot_count_its_own_link_as_independent_support(self):
        rows = [
            capture("seed", "FDE customer evaluation and design"),
            capture("rollout", "Design and evaluation before rollout"),
            capture("metrics", "Design measurable delivery milestones"),
            capture("finance", "Financial services partnerships and investment planning"),
        ]
        edges = graph(("seed", "rollout", .6), ("metrics", "rollout", .67),
                      ("finance", "metrics", .63), ("finance", "rollout", .59))
        groups = [{"members": ["rollout", "metrics", "finance"]}]
        cards = related_items(GOAL, rows, edges, groups)
        self.assertEqual({c["id"] for c in cards}, {"seed", "rollout", "metrics"})

    def test_manual_link_supplements_ocr_without_triggering_another_chain(self):
        rows = [
            capture("seed", "FDE deployment and discovery"),
            capture("example", "Discovery during deployment for new customers"),
            capture("linked", "Project milestones and product launch", goal_id=GOAL["id"]),
            capture("close", "Timeline and planning for the next release"),
            capture("drift", "A holiday calendar with product launch dates"),
        ]
        edges = graph(("seed", "example", .6), ("linked", "close", .75),
                      ("close", "drift", .73), ("linked", "drift", .59))
        cards = related_items(GOAL, rows, edges, [])
        self.assertEqual({c["id"] for c in cards}, {"seed", "example", "linked", "close"})
        self.assertEqual([c["id"] for c in cards if c["linked"]], ["linked"])

    def test_strong_neighbor_chain_stops_after_one_extra_step(self):
        rows = [capture("seed", "FDE customer discovery for pilots")]
        rows.extend(capture(key, "Operational runbooks and maintenance windows") for key in "abc")
        edges = graph(("seed", "a", .71), ("a", "b", .70), ("b", "c", .88))
        cards = related_items(GOAL, rows, edges, [])
        self.assertEqual([c["id"] for c in cards], ["seed", "a", "b"])

    def test_cooldown_and_explicit_feedback_only_limit_suggestions(self):
        rows = [
            capture("linked", "Document interview questions and acceptance criteria",
                    goal_id=GOAL["id"], goal_linked_at=NOW),
            capture("recent", "FDE interview training and documentation", last_shown_at=NOW-timedelta(days=2)),
            capture("dismissed", "FDE feedback from meetings and followups", rating="off_topic"),
        ]
        cards = related_items(GOAL, rows, {}, [])
        with patch("app.topic_search.load_topic", return_value=(rows, cards, {}, NOW)):
            feed = recommendations_for_goal(GOAL)
            library = topic_search(GOAL)
        self.assertEqual(feed["items"], [])
        self.assertEqual(feed["library_count"], 3)
        self.assertEqual(len(feed["related"]), 3)
        self.assertEqual([r["topic_match"] for r in library], feed["related"])
        self.assertTrue(all("last_shown_at" not in row for row in library))

    def test_topic_filters_apply_before_paging_and_exact_filter_still_means_linked(self):
        rows = [capture(str(i), "FDE", category="A" if i else "B") for i in range(27)]
        rows[-1].update(goal_id=GOAL["id"])
        db = MagicMock()
        db.__enter__.return_value = db
        db.execute.return_value.fetchone.return_value = {"total_count": 27, "category_count": 2}
        with (patch.object(main, "connect", return_value=db),
              patch.object(main, "list_goals", return_value={"items": [GOAL]}),
              patch.object(main, "topic_search", return_value=rows) as search,
              patch.object(main, "hybrid_search") as ordinary):
            page = main.list_asset_page("fde", category="A", page=2, sort_by="relevance")
            linked = main.list_asset_page("FDE", goal_id=uuid.UUID(GOAL["id"]))
        search.assert_called_with(GOAL)
        ordinary.assert_not_called()
        self.assertEqual(page["total_count"], 26)
        self.assertEqual([r["id"] for r in page["items"]], ["25", "26"])
        self.assertEqual([r["id"] for r in linked["items"]], ["26"])
