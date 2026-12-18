"""Paired, local replay of decision 29. Only aggregate numbers leave this module."""

import math

import requests

from . import services, vision

_MISS = 6  # All ranks outside the first five tie and earn zero reciprocal rank.


class EvaluationUnavailable(Exception):
    """The comparison cannot run with the required local retrieval signals."""


def local_embed(query: str) -> list[float]:
    """Avoid production's fallback to a different retrieval mode during scoring."""
    model = services.OLLAMA_EMBED_MODEL
    if model not in {"nomic-embed-text", "nomic-embed-text:latest"}:
        raise EvaluationUnavailable
    try:
        base = vision.local_endpoint()
        with requests.Session() as client:
            client.trust_env = False
            check = client.post(base + "/api/show", json={"model": model},
                                allow_redirects=False, timeout=5)
            if check.status_code != 200:
                raise EvaluationUnavailable
            info = check.json()
            if (not isinstance(info, dict) or info.get("remote_host") or info.get("remote_model")
                    or "embedding" not in (info.get("capabilities") or [])):
                raise EvaluationUnavailable
            result = client.post(base + "/api/embed", json={"model": model, "input": query[:8000]},
                                 allow_redirects=False, timeout=20)
            if result.status_code != 200:
                raise EvaluationUnavailable
            vector = result.json()["embeddings"][0]
            if (not isinstance(vector, list) or len(vector) != services.EMBEDDING_DIMENSIONS
                    or not all(type(x) in (int, float) and math.isfinite(x) for x in vector)
                    or not any(vector)):
                raise EvaluationUnavailable
            return vector
    except (vision.VisionUnavailable, requests.RequestException, ValueError, TypeError,
            OverflowError, IndexError, KeyError):
        raise EvaluationUnavailable from None


def _pair(connection, query, embedding, targets, limit):
    # Query each candidate pool once. Both rankers see exactly the same rows
    # in the same order, even if several candidates tie on their SQL scores.
    cap = services.search_candidate_limit(limit)
    keyword = services.keyword_search(query, cap, snapshot=connection)
    vector = services.vector_search(embedding, cap, snapshot=connection)
    visual = services.visual_search(query, embedding, cap, snapshot=connection)

    def first_hit(current):
        # 8d675ba already protected exact text at the visual merge, but only
        # when visual candidates existed. Both ranking changes are isolated here.
        text = services.merge_search_results(keyword, vector, len(keyword) + len(vector), exact_first=current)
        rows = services.blend_visual_results(text, visual, limit, services.RRF_RANK_CONSTANT,
                                             supported_first=current)
        return next((i for i, row in enumerate(rows[:5], 1) if str(row["id"]) in targets), _MISS)

    return first_hit(False), first_hit(True)


def _metrics(pairs):
    def hits(ranks):
        return {
            "hit_at_1": ranks.count(1),
            "hit_at_5": len(ranks) - ranks.count(_MISS),
            "mrr_at_5": round(math.fsum(1 / r for r in ranks if r != _MISS) / len(ranks), 4),
        }

    return {
        "before": hits([old for old, new in pairs]),
        "after": hits([new for old, new in pairs]),
        "improved": sum(new < old for old, new in pairs),
        "tied": sum(new == old for old, new in pairs),
        "regressed": sum(new > old for old, new in pairs),
    }


def _overlap(library, ask, arm):
    counts = {"both": 0, "library_only": 0, "ask_only": 0, "neither": 0}
    for left, right in zip(library, ask, strict=True):
        if left[arm] != _MISS:
            counts["both" if right[arm] != _MISS else "library_only"] += 1
        else:
            counts["ask_only" if right[arm] != _MISS else "neither"] += 1
    return counts


def score(entries, connection):
    """Run both hybrid candidate limits in the caller's read-only repeatable snapshot."""
    index = connection.execute("""
        SELECT count(*) AS total, count(embedding) > 0 AS has_text,
               count(visual_embedding) FILTER (WHERE visual_context->>'description' <> '') > 0 AS has_visual
        FROM screenshots
    """).fetchone()
    if not entries or not index["has_text"] or not index["has_visual"]:
        raise EvaluationUnavailable

    library, ask = [], []
    for entry in entries:
        query = services.normalize_search_query(entry["query"])
        targets = set(entry["target_ids"])
        if not query or not targets:
            # An unidentified target stays in the denominator for both arms.
            library.append((_MISS, _MISS))
            ask.append((_MISS, _MISS))
            continue
        embedding = local_embed(query)
        library.append(_pair(connection, query, embedding, targets, index["total"]))
        ask.append(_pair(connection, query, embedding, targets, 5))

    return {
        "library": _metrics(library),
        "ask": _metrics(ask),
        "overlap": {"before": _overlap(library, ask, 0), "after": _overlap(library, ask, 1)},
    }
