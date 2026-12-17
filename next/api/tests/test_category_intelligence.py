import unittest
from itertools import combinations
from unittest.mock import patch

from app import category_discovery as discovery
from app import category_matching as matching
from app.category_confidence import calibrate, select_policy


def example(score=.75, strong=True, supported=False):
    return {"category": "Gardening", "score": score, "strong": strong, "supported": supported}


class ConfidenceTests(unittest.TestCase):
    def setUp(self):
        self.good = [(True, example(.95), .25)] * 8
        self.other = [(False, None, 0)] * 8

    def test_small_samples_and_ties_keep_the_default(self):
        wrong = [(False, example(.57), .14)]
        for samples in [[], self.good[:4] + self.other + wrong, self.good + self.other[:3] + wrong]:
            policy = select_policy(samples)
            self.assertFalse(policy["ready"])
            self.assertEqual(policy["level"], "standard")
        policy = select_policy(self.good + self.other)
        self.assertTrue(policy["ready"])
        self.assertEqual(policy["level"], "standard")

    def test_tighten_only_for_better_replay_and_recover_when_feedback_changes(self):
        for score, level in [(.59, "careful"), (.78, "strict")]:
            samples = self.good + self.other + [(False, example(score), .25)]
            changed = select_policy(samples)
            self.assertEqual(changed["level"], level)
            self.assertEqual(changed["baseline"]["incorrect"], 1)
            self.assertEqual(changed["replay"]["incorrect"], 0)
            self.assertEqual(select_policy(samples[:-1])["level"], "standard")
        poor_trade = [(True, example(.5), .11)] * 7 + self.other + [(False, example(.5), .11)]
        self.assertEqual(select_policy(poor_trade)["level"], "standard")

    def test_flexible_requires_two_gains_no_false_positive_and_enough_examples(self):
        borderline = example(.45, False, True)
        examples = self.good[:6] + [(True, borderline, .33)] * 2
        self.assertEqual(select_policy(examples + self.other)["level"], "supported")
        self.assertEqual(select_policy(examples + self.other[:-1])["level"], "standard")
        self.assertEqual(select_policy(examples + self.other + [(False, borderline, .33)])["level"], "standard")
        self.assertEqual(select_policy(examples[:-1] + self.good[:1] + self.other)["level"], "standard")

    def test_replay_counts_explicit_rejections_once_and_ignores_unknowns(self):
        cases = [(None, [], [example()]), ("Gardening", [], [example()]),
                 (None, ["Gardening"], [example()]), ("Travel", ["Gardening"], [example()])]
        result = calibrate(["Gardening", "Travel"], cases)
        self.assertEqual(result["Gardening"]["negative"], 2)
        self.assertEqual(result["Gardening"]["replay"], {"matched": 1, "incorrect": 2, "missed": 0})
        self.assertEqual(result["Travel"]["negative"], 1)
        self.assertEqual(result["Travel"]["replay"]["missed"], 1)

    def test_policy_changes_actual_rank_but_never_bypasses_dismissal_or_close_call(self):
        profile = matching.prepare({"name": "Gardening", "description": "", "keywords": ["pruning", "seeds"]})
        row = {"title": "", "tags": [], "why_saved": "", "extracted_text": "pruning"}
        signals = {"Gardening": {"positive": .72}}
        flexible = {"Gardening": {"level": "supported"}}
        self.assertEqual(matching.rank(row, [profile], signals, [], flexible)[0]["confidence"], "strong")
        self.assertEqual(matching.rank(row, [profile], signals, [profile["name"]], flexible), [])
        other = {**profile, "name": "Trees"}
        signals["Trees"] = {"positive": .72}
        self.assertEqual(matching.rank(row, [profile, other], signals, [], flexible)[0]["confidence"], "possible")
        signals["Gardening"]["negative"] = .64
        self.assertEqual(matching.rank(row, [profile], signals, [], flexible)[0]["confidence"], "possible")
        row["extracted_text"] = "pruning seeds"
        self.assertEqual(matching.rank(row, [profile], {}, [])[0]["confidence"], "strong")
        guarded = matching.rank(row, [profile], {}, [], {"Gardening": {"level": "careful"}})
        self.assertEqual(guarded[0]["confidence"], "possible")
        self.assertIn("past choices", guarded[0]["reasons"][-1])


def row(i, text, **fields):
    return {"id": str(i), "title": "", "extracted_text": text, "why_saved": "",
            "tags": [], "category": "Unsorted", "archived": False, "review_status": "needs_review",
            "original_name": "fixture.png", "indexed": False, **fields}


class CategoryDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.rows = [row(i, "coral reef diving " + term) for i, term in enumerate(
            ["fish", "ocean", "currents", "lagoon"])]
        self.pairs = [{"source": a["id"], "target": b["id"], "similarity": .75}
                      for a, b in combinations(self.rows, 2)]

    def test_offline_no_notes_tags_or_links_needed_and_order_does_not_change_identity(self):
        [idea] = discovery.propose(self.rows, [], [])
        self.assertEqual(len(idea["examples"]), 4)
        self.assertEqual(idea["eligible"], 4)
        self.assertEqual(idea["support"], [4, 4])
        self.assertEqual(discovery.propose(self.rows[::-1], [], []), [idea])
        self.assertEqual(discovery.propose(self.rows, [], [{"name": idea["name"], "aliases": []}]), [])
        self.assertEqual(discovery.propose(self.rows, [], [{"name": "Ocean", "aliases": [idea["name"]]}]), [])

    def test_duplicates_noise_archived_and_reviewed_unsorted_do_not_create_topics(self):
        self.assertFalse(discovery.propose(self.rows[:2], [], []))
        repeated = [row(i, "coral reef diving fish") for i in range(4)]
        self.assertFalse(discovery.propose(repeated, self.pairs, []))
        noise = [row(i, "follow comments video share views today " + text)
                 for i, text in enumerate(["fish", "plants", "cars"])]
        self.assertFalse(discovery.propose(noise, self.pairs, []))
        self.rows[0]["archived"] = True
        self.rows[1]["review_status"] = "confirmed"
        self.assertFalse(discovery.propose(self.rows, self.pairs, []))

    def test_vector_group_can_rely_on_recurring_visual_topics_and_distinct_text(self):
        rows = [row(i, text, indexed=True, visual_context={"topics": ["coral", "snorkeling"]})
                for i, text in enumerate(["sea", "fish", "boats"])]
        self.assertFalse(discovery.propose(rows, [], []))
        self.assertFalse(discovery.propose(rows, [{**p, "similarity": .50} for p in self.pairs], []))
        [idea] = discovery.propose(rows, self.pairs, [])
        self.assertEqual(idea["eligible"], 3)
        self.assertEqual(set(idea["keywords"]), {"coral", "snorkeling"})

    def test_history_survives_an_extra_capture_and_protected_items_remain_examples(self):
        history = [{"members": ["0", "1", "2"], "created": False}]
        self.rows[0].update(category="Other", review_status="category_confirmed")
        [idea] = discovery.propose(self.rows, self.pairs, [], history)
        self.assertTrue(idea["hidden"])
        self.assertEqual(idea["eligible"], 3)
        self.assertEqual(sum(r["protected"] for r in idea["examples"]), 1)
        history[0]["created"] = True
        self.assertFalse(discovery.propose(self.rows, self.pairs, [], history))
        for item in self.rows[:3]:
            item.update(category="Ocean")
        self.assertFalse(discovery.propose(self.rows, self.pairs, []))

    def test_model_receives_only_shared_terms_and_cannot_invent_or_duplicate_names(self):
        ideas = discovery.propose(self.rows, self.pairs, [])
        with patch.object(discovery, "structured_chat") as model:
            for name, expected in [("Coral Diving", True), ("Travel Recipes", False), ("Coral Tourism", False),
                                   ("Reef Diving", False), ("Coral <Diving>", False), ("Coral Diving Travel", False)]:
                model.return_value = discovery.TopicNames(labels=[{"index": 0, "name": name}])
                result = discovery.suggest_names(ideas, ["Reef Diving"])
                self.assertEqual(bool(result), expected)
                payload = model.call_args.args[0]
                self.assertEqual(payload, [{"index": 0, "keywords": ideas[0]["keywords"]}])
            model.side_effect = discovery.VisionUnavailable()
            self.assertEqual(discovery.suggest_names(ideas, []), {})
