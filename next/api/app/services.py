import hashlib
import re
import shutil
import subprocess
from contextlib import nullcontext
from pathlib import Path
import requests
from .config import (
    EMBEDDING_DIMENSIONS,
    OLLAMA_BASE_URL,
    OLLAMA_CHAT_MODEL,
    OLLAMA_EMBED_MODEL,
)
from .database import connect
from .passages import normalize_search_query
from .visual_retrieval import blend_visual_results, visual_search

# Similarity values are cosine similarities from the configured local embedding model.
# Keep the cutoff conservative when keyword search already found exact text matches.
MIN_SEMANTIC_SCORE = 0.50
MIN_SEMANTIC_SCORE_WITH_EXACT_MATCH = 0.52
MIN_CONNECTION_SIMILARITY = 0.62
RRF_RANK_CONSTANT = 60
KEYWORD_RANK_WEIGHT = 0.4
SEMANTIC_RANK_WEIGHT = 0.6

def extract_text(path: Path) -> str:
    return extract_text_with_status(path)[0]


def extract_text_with_status(path: Path) -> tuple[str, str]:
    tesseract = shutil.which("tesseract")
    if not tesseract:
        return "", "OCR unavailable"
    try:
        result = subprocess.run([tesseract, str(path), "stdout"], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "", "OCR timed out"
    if result.returncode != 0:
        return "", "OCR error"
    text = result.stdout.strip()[:100_000]
    return text, "Text extracted" if text else "No text detected"


def embed(text: str) -> list[float] | None:
    if not text.strip():
        return None
    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/embed",
            json={"model": OLLAMA_EMBED_MODEL, "input": text[:8000]},
            timeout=20,
        )
        response.raise_for_status()
        vector = response.json()["embeddings"][0]
        return vector if len(vector) == EMBEDDING_DIMENSIONS else None
    except (requests.RequestException, KeyError, IndexError, ValueError):
        return None


def save_embedding(asset_id: str, text: str, why_saved: str = "") -> str:
    # Keep the note stored independently while allowing semantic search to find it.
    vector = embed(f"{text}\nUser's reason for saving: {why_saved}" if why_saved.strip() else text)
    status = "ready" if vector is not None else "unavailable" if text.strip() else "not_applicable"
    with connect() as connection:
        connection.execute("UPDATE screenshots SET embedding = %s, embedding_status = %s WHERE id = %s", (vector, status, asset_id))
    return status


def keyword_search(query: str, limit: int = 8, *, snapshot=None) -> list[dict]:
    with (nullcontext(snapshot) if snapshot is not None else connect()) as connection:
        return connection.execute("""
            WITH parsed AS (
                SELECT plainto_tsquery('english', %s) AS exact_query,
                       to_tsquery(
                           'english',
                           COALESCE(
                               string_agg(term_query::text, ' | '),
                               plainto_tsquery('english', %s)::text
                           )
                       ) AS broad_query
                FROM (
                    SELECT plainto_tsquery('english', term) AS term_query
                    FROM unnest(regexp_split_to_array(%s, '[^[:alnum:]]+')) AS terms(term)
                ) AS parsed_terms
                WHERE numnode(term_query) > 0
            ), documents AS (
                SELECT s.*, g.name AS goal_name, g.kind AS goal_kind,
                   to_tsvector('english', coalesce(s.extracted_text, '') || ' ' ||
                       coalesce(s.why_saved, '') || ' ' || coalesce(s.original_name, '') || ' ' ||
                       coalesce(s.title, '') || ' ' || coalesce(s.category, '') || ' ' ||
                       coalesce(s.tags_text, '') || ' ' || coalesce(array_to_string(c.aliases, ' '), '')) AS search_vector,
                       parsed.exact_query,
                       parsed.broad_query
                FROM screenshots s LEFT JOIN goals g ON g.id=s.goal_id
                LEFT JOIN categories c ON c.name=s.category CROSS JOIN parsed
            )
            SELECT id, title, original_name, extracted_text, why_saved, goal_id, goal_name, goal_kind, text_status, category, tags, imported_at, review_status, embedding_status,
                   (search_vector @@ exact_query) AS exact_match,
                   ts_rank(search_vector, exact_query) AS exact_score,
                   ts_rank(search_vector, broad_query) AS score
            FROM documents
            WHERE search_vector @@ exact_query OR search_vector @@ broad_query
            ORDER BY (search_vector @@ exact_query) DESC, score DESC, imported_at DESC
            LIMIT %s
        """, (query, query, query, limit)).fetchall()


def vector_search(vector: list[float] | None, limit: int = 8, *, snapshot=None) -> list[dict]:
    if vector is None:
        return []
    with (nullcontext(snapshot) if snapshot is not None else connect()) as connection:
        return connection.execute("""
            SELECT s.id, s.title, s.original_name, s.extracted_text, s.why_saved, s.goal_id,
                   g.name AS goal_name, g.kind AS goal_kind, s.text_status, s.category, s.tags, s.review_status, s.embedding_status, s.imported_at,
                   1 - (embedding <=> %s::vector) AS score
            FROM screenshots s LEFT JOIN goals g ON g.id=s.goal_id
            WHERE s.embedding IS NOT NULL
            ORDER BY s.embedding <=> %s::vector
            LIMIT %s
        """, (vector, vector, limit)).fetchall()


def merge_search_results(keyword: list[dict], vector: list[dict], limit: int = 8, *, exact_first=True) -> list[dict]:
    """Keep all-term hits first unless replaying the previous text order."""
    merged: dict[str, dict] = {}
    exact_matches = [item for item in keyword if item["exact_match"]]
    for rank, item in enumerate(keyword, start=1):
        result = dict(item)
        result["match_type"] = "exact" if item["exact_match"] else "keyword"
        result["keyword_score"] = float(item.get("exact_score" if item["exact_match"] else "score") or 0.0)
        result["keyword_rank"] = rank
        result["fusion_score"] = KEYWORD_RANK_WEIGHT / (RRF_RANK_CONSTANT + rank)
        merged[str(item["id"])] = result

    semantic_cutoff = MIN_SEMANTIC_SCORE_WITH_EXACT_MATCH if exact_matches else MIN_SEMANTIC_SCORE
    for rank, item in enumerate(vector, start=1):
        similarity = float(item.get("score") or 0.0)
        if similarity < semantic_cutoff:
            continue
        key = str(item["id"])
        if key in merged:
            result = merged[key]
        else:
            result = dict(item)
            result["match_type"] = "semantic"
            result["fusion_score"] = 0.0
            merged[key] = result
        result["semantic_score"] = similarity
        result["semantic_rank"] = rank
        result["fusion_score"] += SEMANTIC_RANK_WEIGHT / (RRF_RANK_CONSTANT + rank)
        result["match_score"] = result["fusion_score"]

    return sorted(
        merged.values(),
        key=lambda item: (
            exact_first and item["match_type"] == "exact",
            item["fusion_score"],
            item.get("semantic_score", 0.0),
            item.get("keyword_score", 0.0),
            item.get("imported_at"),
        ),
        reverse=True,
    )[:limit]


def hybrid_search(query: str, limit: int = 8, *, include_visual: bool = True) -> list[dict]:
    """Return relevant matches after removing generic library-question wording."""
    search_query = normalize_search_query(query)
    candidate_limit = search_candidate_limit(limit)
    keyword = keyword_search(search_query, candidate_limit)
    embedding = embed(search_query)
    vector = vector_search(embedding, candidate_limit)
    if not include_visual:
        return merge_search_results(keyword, vector, limit)
    visual = visual_search(search_query, embedding, candidate_limit)
    text = merge_search_results(keyword, vector, len(keyword) + len(vector))
    return blend_visual_results(text, visual, limit, RRF_RANK_CONSTANT)


def search_candidate_limit(limit: int) -> int:
    return max(limit * 2, 10)


def proactive_connection() -> dict:
    with connect() as connection:
        pair = connection.execute("""
            SELECT a.id AS left_id, coalesce(nullif(a.title, ''), a.original_name) AS left_name, a.extracted_text AS left_text,
                   b.id AS right_id, coalesce(nullif(b.title, ''), b.original_name) AS right_name, b.extracted_text AS right_text,
                   1 - (a.embedding <=> b.embedding) AS similarity, f.state AS feedback_state
            FROM screenshots a
            JOIN screenshots b ON a.id < b.id
            LEFT JOIN insight_feedback f ON f.left_id=a.id AND f.right_id=b.id
            WHERE a.embedding IS NOT NULL AND b.embedding IS NOT NULL
              AND length(btrim(a.extracted_text)) >= 20 AND length(btrim(b.extracted_text)) >= 20
              AND 1 - (a.embedding <=> b.embedding) >= %s
              AND coalesce(f.state, '') <> 'dismissed'
            ORDER BY a.embedding <=> b.embedding
            LIMIT 1
        """, (MIN_CONNECTION_SIMILARITY,)).fetchone()
    if not pair:
        return {"message": "No sufficiently strong connection is ready yet. Your screenshots remain saved and searchable.", "sources": []}
    excerpts = f"[1] {pair['left_name']}: {pair['left_text'][:1000]}\n\n[2] {pair['right_name']}: {pair['right_text'][:1000]}"
    prompt = "In 1-2 sentences, suggest one tentative connection between these two saved screenshot excerpts. Be specific, cite [1] and [2], and do not imply the user agrees with either."
    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json={"model": OLLAMA_CHAT_MODEL, "stream": False, "messages": [{"role": "system", "content": prompt + "\n\n" + excerpts}], "options": {"temperature": 0.3}},
            timeout=60,
        )
        response.raise_for_status()
        message = response.json()["message"]["content"].strip()
        message = re.sub(r"^assistant\s*[:\n]+", "", message, flags=re.IGNORECASE).strip()
        if not re.search(r"\[1\]", message) or not re.search(r"\[2\]", message):
            message = "These items have a relatively close semantic match. Review both originals to decide whether the connection is useful."
    except (requests.RequestException, KeyError):
        message = "These are the closest semantic matches in your library. Review both originals to decide whether the connection is useful."
    return {
        "message": message,
        "similarity": float(pair["similarity"]),
        "state": pair["feedback_state"],
        "key": f"{pair['left_id']}:{pair['right_id']}",
        "sources": [
            {"id": str(pair["left_id"]), "original_name": pair["left_name"], "excerpt": pair["left_text"][:360]},
            {"id": str(pair["right_id"]), "original_name": pair["right_name"], "excerpt": pair["right_text"][:360]},
        ],
    }


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()
