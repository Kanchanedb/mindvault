"""Synthetic counterexamples. No queries or identifiers from the private replay."""
import unittest
from unittest.mock import patch

from app import services


def words(key, exact=False):
    return {"id": key, "exact_match": exact, "score": 0.2, "original_name": key + ".png"}


def meaning(key, score):
    return {"id": key, "score": score, "original_name": key + ".png"}


def image(key, hits, similar):
    return {
        "id": key, "visual_context": {"description": "An illustrated guide", "titles": [], "topics": []},
        "by_terms": hits >= 2, "by_similarity": similar,
        "hits": hits, "term_count": 4, "similarity": .77 if similar else .56,
    }


class RankingReplayTests(unittest.TestCase):
    def search(self, keyword, semantic, visual, limit=5, include_visual=True):
        with (patch.object(services, "keyword_search", return_value=keyword),
              patch.object(services, "vector_search", return_value=semantic),
              patch.object(services, "embed", return_value=[1.0]),
              patch.object(services, "visual_search", return_value=visual)):
            return services.hybrid_search("green bicycle near stone bridge", limit, include_visual=include_visual)

    def test_exact_text_survives_five_semantic_neighbors_even_without_visual_results(self):
        keyword = [words("bridge", exact=True)]
        semantic = [meaning(str(i), .65 - i / 100) for i in range(5)] + [meaning("bridge", .51)]
        for visual, enabled in (([], True), ([], False), ([image("other", 4, True)], True)):
            with self.subTest(visual=bool(visual), enabled=enabled):
                results = self.search(keyword, semantic, visual, include_visual=enabled)
                self.assertEqual(results[0]["id"], "bridge")
                self.assertNotIn("semantic_rank", results[0])
                self.assertEqual(len(results), 5)

    def test_both_text_rankings_agree_and_visual_words_corroborate(self):
        keyword = [words(k) for k in ("bridge", "road", "map")]
        semantic = [meaning("bridge", .83), meaning("road", .73), meaning("map", .68)]
        visual = [image("map", 4, True), image("road", 4, False), image("bridge", 2, False)]
        for limit in (1, 5, 80):
            with self.subTest(limit=limit):
                rows = self.search(keyword, semantic, visual, limit)
                self.assertEqual([row["id"] for row in rows], ["bridge", "map", "road"][:limit])
                self.assertEqual(rows[0]["visual_match"]["method"], "terms")

    def test_disagreement_leaves_room_for_a_better_visual_match(self):
        keyword = [words("road"), words("bridge")]
        semantic = [meaning("bridge", .75), meaning("road", .72)]
        visual = [image("bridge", 4, True), image("road", 2, False)]
        rows = self.search(keyword, semantic, visual)
        self.assertEqual([row["id"] for row in rows], ["bridge", "road"])

    def test_top_text_ranks_without_visual_words_can_yield_to_the_visual_result(self):
        keyword = [words("guide"), words("bridge")]
        semantic = [meaning("guide", .65), meaning("bridge", .63)]
        rows = self.search(keyword, semantic, [image("bridge", 4, True), image("guide", 0, True)])
        self.assertEqual([row["id"] for row in rows], ["bridge", "guide"])

    def test_visual_terms_and_similarity_survive_the_ask_cut(self):
        # No text match for the picture. Several partial hits also have text vectors.
        keys = ["trail", "forest", "route", "compass", "wood"]
        keyword = [words(k) for k in keys]
        semantic = [meaning(k, .6) for k in reversed(keys)]
        results = self.search(keyword, semantic, [image("bridge", 4, True)])
        self.assertEqual(results[0]["id"], "bridge")
        self.assertEqual(results[0]["match_type"], "visual")
        self.assertNotIn("keyword_rank", results[0])

    def test_visual_words_and_keyword_survive_a_larger_candidate_pool(self):
        keys = ["trail", "forest", "route", "compass", "wood"]
        keyword = [words(k) for k in keys + ["bridge"]]
        semantic = [meaning(k, .6) for k in reversed(keys)]
        results = self.search(keyword, semantic, [image("bridge", 3, False)], limit=80)
        self.assertEqual(results[0]["id"], "bridge")
        self.assertEqual(results[0]["match_type"], "keyword")

    def test_a_single_visual_word_does_not_override_a_strong_text_pair(self):
        single = dict(image("logo", 1, True), term_count=1, by_terms=True)
        result = self.search([words("guide")], [meaning("guide", .8)], [single])
        self.assertEqual(result[0]["id"], "guide")
