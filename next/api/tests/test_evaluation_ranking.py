"""Invented trials for the locked human search comparison."""

import unittest
from unittest.mock import MagicMock, call, patch

import requests

from app import evaluation_ranking as replay, services, vision, visual_retrieval


def snapshot(**changes):
    db = MagicMock()
    db.execute.return_value.fetchone.return_value = dict(
        {"total": 80, "has_text": True, "has_visual": True}, **changes)
    return db


def terms(key, exact=False):
    return {"id": key, "exact_match": exact, "score": .1}


def image(key, hits):
    return {"id": key, "visual_context": {"description": "Example"},
            "hits": hits, "term_count": 4, "similarity": .8,
            "by_terms": True, "by_similarity": hits == 4}


class RankingTests(unittest.TestCase):
    def test_same_embedding_and_per_mode_candidates_exact_text_survives_cut(self):
        db = snapshot()
        neighbors = [{"id": str(i), "score": .7} for i in range(5)]
        with (patch.object(replay, "local_embed", return_value=[.1]) as embed,
              patch.object(services, "keyword_search", return_value=[terms("book", True)]) as words,
              patch.object(services, "vector_search", return_value=neighbors) as vectors,
              patch.object(services, "visual_search", return_value=[]) as images):
            result = replay.score([{"query": "What recipes did I save?", "target_ids": ["book"]}], db)
        embed.assert_called_once_with("recipes")
        self.assertEqual(words.call_args_list, [call("recipes", n, snapshot=db) for n in (160, 10)])
        self.assertEqual(vectors.call_args_list, [call([.1], n, snapshot=db) for n in (160, 10)])
        self.assertEqual(images.call_args_list, [call("recipes", [.1], n, snapshot=db) for n in (160, 10)])
        self.assertEqual(result["library"], result["ask"])
        self.assertEqual(result["library"], {
            "before": {"hit_at_1": 0, "hit_at_5": 0, "mrr_at_5": 0},
            "after": {"hit_at_1": 1, "hit_at_5": 1, "mrr_at_5": 1},
            "improved": 1, "tied": 0, "regressed": 0,
        })
        self.assertEqual(result["overlap"]["before"]["neither"], 1)
        self.assertEqual(result["overlap"]["after"]["both"], 1)

    def test_original_visual_order_can_win_or_lose(self):
        keys = ("lantern", "sky")
        with (patch.object(replay, "local_embed", return_value=[.1]),
              patch.object(services, "keyword_search", return_value=[terms(k) for k in keys]),
              patch.object(services, "vector_search", return_value=[{"id": k, "score": .7} for k in keys]),
              patch.object(services, "visual_search", return_value=[image("sky", 4), image("lantern", 2)])):
            result = replay.score([{"query": "glowing paper lights", "target_ids": ["sky"]},
                                   {"query": "night festival", "target_ids": ["lantern"]}], snapshot())
        self.assertEqual(result["ask"]["regressed"], 1)
        self.assertEqual(result["ask"]["improved"], 1)
        self.assertEqual(result["ask"]["before"]["mrr_at_5"], .75)
        self.assertEqual(result["ask"]["after"]["mrr_at_5"], .75)

    def test_first_acceptable_target_unknowns_and_different_misses(self):
        def words(query, cap, *, snapshot):
            if (query == "river" and cap == 10) or (query == "lake" and cap == 160):
                return []
            return [terms(str(i), True) for i in range(1, 7)]

        entries = [
            {"query": "pond", "target_ids": ["5", "2"]},
            {"query": "river", "target_ids": ["1"]},
            {"query": "lake", "target_ids": ["5"]},
            {"query": "sea", "target_ids": ["6"]},
            {"query": "ocean", "target_ids": []},
        ]
        with (patch.object(replay, "local_embed", return_value=[.1]),
              patch.object(services, "keyword_search", side_effect=words),
              patch.object(services, "vector_search", return_value=[{"id": "other", "score": .7}]),
              patch.object(services, "visual_search", return_value=[image("other", 4)])):
            result = replay.score(entries, snapshot())
        self.assertEqual(result["library"]["before"], {"hit_at_1": 1, "hit_at_5": 2, "mrr_at_5": .3})
        self.assertEqual(result["ask"]["after"], {"hit_at_1": 0, "hit_at_5": 2, "mrr_at_5": .14})
        for arm in ("before", "after"):
            self.assertEqual(result["overlap"][arm], {"both": 1, "ask_only": 1, "library_only": 1, "neither": 2})
        self.assertEqual(result["ask"]["tied"], 5)

    def test_no_partial_result_when_index_or_embedding_unavailable(self):
        entries = [{"query": "paper", "target_ids": ["a"]}]
        with patch.object(replay, "local_embed", side_effect=replay.EvaluationUnavailable) as embed:
            for db in (snapshot(has_text=False), snapshot(has_visual=False)):
                with self.assertRaises(replay.EvaluationUnavailable):
                    replay.score(entries, db)
            embed.assert_not_called()
            with self.assertRaises(replay.EvaluationUnavailable):
                replay.score(entries, snapshot())

    def test_candidate_queries_share_the_callers_snapshot_without_closing_it(self):
        db = snapshot()
        with patch.object(services, "connect") as text, patch.object(visual_retrieval, "connect") as visual:
            services.keyword_search("trees", 10, snapshot=db)
            services.vector_search([.2], 10, snapshot=db)
            services.visual_search("trees", [.2], 10, snapshot=db)
        self.assertEqual(db.execute.call_count, 3)
        text.assert_not_called()
        visual.assert_not_called()
        db.close.assert_not_called()
        db.__exit__.assert_not_called()


class LocalEmbeddingTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(vision, "OLLAMA_BASE_URL", "http://localhost:11434"))
        self.enterContext(patch.object(services, "OLLAMA_EMBED_MODEL", "nomic-embed-text"))
        self.session = self.enterContext(patch.object(requests, "Session"))
        self.client = self.session.return_value.__enter__.return_value
        self.show = MagicMock(status_code=200)
        self.show.json.return_value = {"capabilities": ["embedding"]}
        self.embed = MagicMock(status_code=200)
        self.vector = [1.] + [0.] * (services.EMBEDDING_DIMENSIONS - 1)
        self.embed.json.return_value = {"embeddings": [self.vector]}
        self.client.post.side_effect = [self.show, self.embed]

    def test_only_checked_loopback_receives_query(self):
        self.assertEqual(replay.local_embed("paper"), self.vector)
        self.assertFalse(self.client.trust_env)
        self.assertEqual(self.client.post.call_args_list, [
            call("http://127.0.0.1:11434/api/show", json={"model": "nomic-embed-text"},
                 allow_redirects=False, timeout=5),
            call("http://127.0.0.1:11434/api/embed", json={"model": "nomic-embed-text", "input": "paper"},
                 allow_redirects=False, timeout=20),
        ])

    def test_refuse_nonlocal_endpoints_or_unknown_models_before_contact(self):
        with (patch.object(vision, "OLLAMA_BASE_URL", "https://example.invalid"),
              self.assertRaises(replay.EvaluationUnavailable)):
            replay.local_embed("paper")
        with (patch.object(services, "OLLAMA_EMBED_MODEL", "other"),
              self.assertRaises(replay.EvaluationUnavailable)):
            replay.local_embed("paper")
        self.session.assert_not_called()

    def test_no_query_sent_to_remote_model_or_redirect(self):
        for status, info in ((200, {"remote_host": "elsewhere"}), (200, {"remote_model": "other"}), (302, {})):
            self.show.status_code = status
            self.show.json.return_value = {"capabilities": ["embedding"], **info}
            self.client.post.reset_mock()
            self.client.post.side_effect = [self.show]
            with self.assertRaises(replay.EvaluationUnavailable):
                replay.local_embed("paper")
            self.assertEqual(self.client.post.call_count, 1)

    def test_no_fallback_for_malformed_vectors_or_network_errors(self):
        for vector in ([1.], [0.] * len(self.vector), [float("nan")] + self.vector[1:]):
            self.embed.json.return_value = {"embeddings": [vector]}
            self.client.post.side_effect = [self.show, self.embed]
            with self.assertRaises(replay.EvaluationUnavailable):
                replay.local_embed("paper")
        self.client.post.side_effect = requests.Timeout()
        with self.assertRaises(replay.EvaluationUnavailable):
            replay.local_embed("paper")
