"""Find previously analyzed originals. Generated text is a retrieval hint only."""

from contextlib import nullcontext

from .config import OLLAMA_EMBED_MODEL
from .database import connect

MIN_VISUAL_SIMILARITY = 0.70


def visual_search(query: str, vector: list[float] | None, limit: int, *, snapshot=None) -> list[dict]:
    # Only compare vectors produced by the same embedding family. Analyzed
    # screenshots remain searchable by their stored words when Ollama is down.
    if OLLAMA_EMBED_MODEL not in {"nomic-embed-text", "nomic-embed-text:latest"}:
        vector = None
    with (nullcontext(snapshot) if snapshot is not None else connect()) as connection:
        return connection.execute("""
            WITH terms AS (
                SELECT tsvector_to_array(to_tsvector('english', %s)) AS wanted
            ), scored AS (
                SELECT s.id, s.title, s.original_name, s.extracted_text, s.why_saved, s.goal_id,
                       g.name AS goal_name, g.kind AS goal_kind, s.text_status, s.category,
                       s.tags, s.review_status, s.embedding_status, s.imported_at, s.visual_context,
                       cardinality(wanted) AS term_count,
                       cardinality(ARRAY(
                           SELECT unnest(wanted)
                           INTERSECT
                           SELECT unnest(tsvector_to_array(to_tsvector('english',
                               concat_ws(' ', s.visual_context->>'description',
                                         s.visual_context->>'topics', s.visual_context->>'titles'))))
                       )) AS hits,
                       1 - (s.visual_embedding <=> %s::vector) AS similarity
                FROM screenshots s CROSS JOIN terms LEFT JOIN goals g ON g.id=s.goal_id
                WHERE s.visual_context->>'description' <> ''
            ), candidates AS (
                SELECT *, hits >= least(2, term_count) AND 2 * hits >= term_count AS by_terms,
                       coalesce(similarity BETWEEN %s AND 1.000001, false) AS by_similarity
                FROM scored WHERE term_count > 0
            )
            SELECT * FROM candidates WHERE by_terms OR by_similarity
            ORDER BY (by_terms AND by_similarity) DESC, hits DESC, similarity DESC NULLS LAST,
                     imported_at DESC, id
            LIMIT %s
        """, (query, vector, MIN_VISUAL_SIMILARITY, limit)).fetchall()


def blend_visual_results(text: list[dict], visual: list[dict], limit: int, rank_constant: int,
                         *, supported_first=True) -> list[dict]:
    """Combine independent ranks once per original, protecting exact text matches."""
    if not visual:
        return text[:limit]
    results = {str(row["id"]): dict(row) for row in text}
    supported = set()
    for rank, candidate in enumerate(visual, 1):
        row = dict(candidate)
        context = row.pop("visual_context")
        terms, similar = row.pop("by_terms"), row.pop("by_similarity")
        hits = row.pop("hits")
        full = hits == row.pop("term_count")
        row.pop("similarity")
        method = "both" if terms and similar else "terms" if terms else "similarity"
        # A single visual signal sits between a broad keyword hit and text
        # similarity. Full word coverage or agreement earns a stronger vote.
        weight = 0.8 if method == "both" else 0.7 if full else 0.5
        key = str(row["id"])
        if key not in results:
            results[key] = dict(row, match_type="visual", fusion_score=0.0)
        item = results[key]
        # Partial text hits can collect two votes. Give a multiword visual
        # match comparable protection only with a second supporting signal.
        if terms and hits >= 2 and (similar or "keyword_rank" in item):
            supported.add(key)
        item["visual_match"] = {
            "method": method, "description": context["description"],
            "topics": context.get("topics", []), "titles": context.get("titles", []),
        }
        item["fusion_score"] += weight / (rank_constant + rank)
        item["match_score"] = item["fusion_score"]

    def priority(item):
        # A larger visual weight alone can otherwise displace the leader of
        # both text rankings even when its visual words also match the query.
        text_leader = item.get("keyword_rank") == item.get("semantic_rank") == 1
        has_support = supported_first and str(item["id"]) in supported
        return item["match_type"] == "exact", text_leader and has_support, has_support, item["fusion_score"]

    return sorted(results.values(), key=priority, reverse=True)[:limit]
