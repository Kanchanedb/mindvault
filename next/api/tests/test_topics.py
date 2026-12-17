import unittest

from app.topics import build_topic_graph


def screenshot(key, title, text, *, indexed=True, note=""):
    return {"id": key, "title": title, "original_name": f"{key}.png", "extracted_text": text,
            "why_saved": note, "category": "Unsorted", "goal_id": None, "indexed": indexed}


def match(left, right, score):
    return {"source": left, "target": right, "similarity": score}


class TopicTests(unittest.TestCase):
    def test_repeated_slide_counts_once_and_complementary_material_survives(self):
        text = ("A field notebook records the time and location of every observation. "
                "Use the same instrument settings across the entire survey.")
        rows = [
            screenshot("methods", "Survey methods", text, note="Field survey"),
            screenshot("repeat", "", text + " Presenter B"),
            screenshot("example", "Sampling error", "Compare repeat observations to estimate sampling error."),
            screenshot("solo", "", "An image with no semantic index yet.", indexed=False),
        ]
        result = build_topic_graph(rows, [match("methods", "repeat", .895), match("methods", "example", .724),
                                          match("repeat", "example", .664)], {})
        topic, = result["topics"]
        self.assertEqual(set(topic["members"]), {"methods", "repeat", "example"})
        self.assertEqual(set(topic["highlights"]), {"methods", "example"})
        self.assertEqual({entry["id"] for entry in topic["evidence"]}, {"methods", "example"})
        self.assertEqual(result["home_topic_ids"], [topic["id"]])
        by_id = {node["id"]: node for node in result["nodes"]}
        self.assertEqual(by_id["repeat"]["representative_id"], "methods")
        self.assertIsNone(by_id["solo"]["topic_id"])
        self.assertFalse(by_id["solo"]["indexed"])
        self.assertEqual(len(result["edges"]), 3)

    def test_summary_cites_its_actual_pair_and_includes_context_beyond_display_title(self):
        rows = [
            screenshot("a", "Anchor", "88 @@"),
            screenshot("b", "Streams", "#" * 420 + "\n\nSurvey crews collect stream samples after snowfall "
                       "and repeat their measurements at regular intervals to document seasonal changes "
                       "in the spring runoff. " + "They also record flood marks on nearby banks. " * 9),
            screenshot("c", "Soil", "Survey crews estimate soil moisture by comparing root samples."),
        ]
        edges = [match("a", "b", .8), match("a", "c", .8), match("b", "c", .8)]
        topic, = build_topic_graph(rows, edges, {})["topics"]
        self.assertEqual(topic["highlights"][0], "a")
        excerpts = {entry["id"]: entry["excerpt"] for entry in topic["evidence"]}
        self.assertEqual(set(excerpts), {"b", "c"})
        self.assertIn("stream samples", topic["summary"])
        self.assertIn("soil moisture", topic["summary"])
        self.assertTrue(excerpts["b"].startswith("Survey crews collect"))
        self.assertIn("seasonal changes", excerpts["b"])
        for row in rows[1:]:
            text = excerpts[row["id"]]
            self.assertLessEqual(len(text), 400)
            self.assertIn(text, " ".join(row["extracted_text"].split()))

    def test_fallback_uses_readable_originals_and_duplicate_only_groups_supply_no_pair(self):
        rows = [screenshot("a", "Anchor", ""), screenshot("b", "Wind", "Air speed"),
                screenshot("c", "Water", "Streams carry sediment downstream.")]
        edges = [match("a", "b", .8), match("a", "c", .8), match("b", "c", .8)]
        topic, = build_topic_graph(rows, edges, {})["topics"]
        self.assertEqual({entry["id"] for entry in topic["evidence"]}, {"b", "c"})
        self.assertIn("Wind", topic["summary"])
        self.assertIn("Water", topic["summary"])

        repeated = "These captures show the same weather forecast for the upcoming weekend."
        duplicates = [screenshot("a", "Forecast", repeated), screenshot("b", "", repeated)]
        only_versions, = build_topic_graph(duplicates, [match("a", "b", .99)], {})["topics"]
        self.assertEqual(only_versions["evidence"], [])

    def test_home_caps_at_five_and_replaces_dismissed_topic_without_removing_its_map_nodes(self):
        rows, edges = [], []
        for i in range(6):
            a, b = f"source-{i}", f"example-{i}"
            rows += [screenshot(a, "Source", "The first example."), screenshot(b, "Example", "A second observation.")]
            edges.append(match(a, b, .82 - i * .01))
        data = build_topic_graph(rows, edges, {})
        first = data["home_topic_ids"][0]
        self.assertEqual(len(data["home_topic_ids"]), 5)
        updated = build_topic_graph(rows, edges, {first: "dismissed"})
        self.assertEqual(len(updated["home_topic_ids"]), 5)
        self.assertNotIn(first, updated["home_topic_ids"])
        self.assertIn(first, {t["id"] for t in updated["topics"]})
        self.assertEqual(len(updated["nodes"]), len(rows))

    def test_a_single_weak_bridge_does_not_merge_distinct_groups(self):
        keys = ["a", "b", "c", "x", "y", "z"]
        rows = [screenshot(k, k, "Independent evidence") for k in keys]
        edges = [match(a, b, .81) for a, b in [("a", "b"), ("b", "c"), ("a", "c"),
                                               ("x", "y"), ("y", "z"), ("x", "z")]]
        edges += [match("a", "x", .63), match("b", "z", .61)]
        data = build_topic_graph(rows, edges, {})
        self.assertEqual({frozenset(t["members"]) for t in data["topics"]},
                         {frozenset("abc"), frozenset("xyz")})
        self.assertIn(.63, {e["similarity"] for e in data["edges"]})
        self.assertNotIn(.61, {e["similarity"] for e in data["edges"]})
