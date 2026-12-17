import unittest
from unittest.mock import patch

import requests

from app import main, theme_answer


def library():
    texts = [
        "Insulate the water tank to retain heat overnight.",
        "Thermal insulation reduces heat loss in the tank.",
    ]
    nodes = [{"id": str(i), "representative_id": str(i), "indexed": True, "title": "Tank notes",
              "filename": f"capture-{i}.png"} for i in range(2)]
    topic = {"title": "Tank insulation", "summary": "The two captures describe tank insulation.",
             "members": ["0", "1"], "evidence": [{"id": str(i), "excerpt": text} for i, text in enumerate(texts)]}
    return {"nodes": nodes, "topics": [topic], "home_topic_ids": []}


class ThemeAnswerTests(unittest.TestCase):
    def test_global_ask_uses_the_map_and_cites_its_checked_interpretation(self):
        draft = "Keeping water warm\nTank insulation helps retain heat overnight."
        verdict = '{"supported": true}'
        with patch.object(main, "library_topics", return_value=library()), \
             patch.object(main, "hybrid_search") as direct, \
             patch.object(theme_answer, "local_chat", side_effect=[draft, verdict]):
            result = main.ask_mindvault(main.AskQuestion(question="What themes appear across my library?"))
        direct.assert_not_called()
        self.assertIn("Keeping water warm", result["answer"])
        self.assertIn("2 distinct screenshots", result["answer"])
        self.assertIn("[1] [2]", result["answer"])
        self.assertEqual([s["id"] for s in result["sources"]], ["0", "1"])
        self.assertEqual(result["sources"][1]["excerpt"], library()["topics"][0]["evidence"][1]["excerpt"])

    def test_a_narrow_question_bypasses_library_wide_synthesis(self):
        with patch.object(main, "library_topics") as topics, \
             patch.object(main, "hybrid_search", return_value=[]) as direct:
            main.ask_mindvault(main.AskQuestion(question="What themes are mentioned in my design screenshot?"))
        topics.assert_not_called()
        direct.assert_called_once()

    def test_unsupported_interpretations_fall_back_to_the_map_evidence(self):
        for response in ("invalid", '{"supported": false}', '{"supported": "true"}'):
            with self.subTest(response=response), patch.object(theme_answer, "local_chat", side_effect=[
                "Winter maintenance\nInsulation conserves heat.", response,
            ]):
                result = theme_answer.answer_library_themes(library())
                self.assertNotIn("Winter maintenance", result["answer"])
                self.assertIn("Tank insulation", result["answer"])
                self.assertEqual(len(result["sources"]), 2)

    def test_offline_uses_cited_topic_map(self):
        with patch.object(theme_answer, "local_chat", side_effect=requests.ConnectionError):
            result = theme_answer.answer_library_themes(library())
        self.assertIn("The two captures describe tank insulation.", result["answer"])
        self.assertEqual(len(result["sources"]), 2)

    def test_repeated_captures_do_not_displace_broader_groups(self):
        graph = {"nodes": [], "topics": [], "home_topic_ids": ["copies"]}
        for name, distinct, copies in [("copies", 2, 10), ("first", 5, 0), ("second", 4, 0), ("third", 3, 0)]:
            members = []
            for i in range(distinct + copies):
                key = f"{name}-{i}"
                members.append(key)
                graph["nodes"].append({"id": key, "representative_id": key if i < distinct else members[0],
                                       "indexed": True, "title": key, "filename": key + ".png"})
            graph["topics"].append({"title": name, "summary": "These images cover a related subject.",
                                    "members": members,
                                    "evidence": [{"id": key, "excerpt": "A saved source."} for key in members[:2]]})
        with patch.object(theme_answer, "local_chat", side_effect=requests.ConnectionError) as offline:
            result = theme_answer.answer_library_themes(graph)
        offline.assert_called_once()
        self.assertIn("4 recurring topic groups", result["answer"])
        self.assertEqual([s["id"] for s in result["sources"]],
                         ["first-0", "first-1", "second-0", "second-1", "third-0", "third-1"])

    def test_singletons_repeats_and_missing_index_do_not_imply_a_theme(self):
        graph = library()
        graph["nodes"][1]["representative_id"] = "0"
        graph["nodes"].append({"id": "unindexed", "indexed": False, "representative_id": "unindexed"})
        with patch.object(theme_answer, "local_chat") as chat:
            result = theme_answer.answer_library_themes(graph)
            empty = theme_answer.answer_library_themes({"nodes": [], "topics": []})
        chat.assert_not_called()
        self.assertIn("2 of 3", result["answer"])
        self.assertEqual(result["sources"], [])
        self.assertIn("empty", empty["answer"])
