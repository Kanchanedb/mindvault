"""Explore a complete topic independently of the timed Home suggestions."""

import math
import re
from collections import Counter, defaultdict

from .database import connect
from .recommendations import MIN_EXAMPLE_SIMILARITY, attach_outcomes, best_match, keywords, rank_suggestions, supporting_excerpt
from .services import MIN_CONNECTION_SIMILARITY, embed
from .topics import build_topic_graph, library_similarities, words


# Match the role even when the title uses initials and the OCR spells it out.
ROLE = re.compile(r"\b(?:f[. ]?d[. ]?es?|forward[\s-]+deployed[\s-]+engineer(?:ing|s)?)\b", re.I)
ACRONYM = re.compile(r"\b[A-Z]{3,8}\b")
EDGE_WITH_SHARED_TERM = .66
STRONG_EDGE = .68


def normalized(text):
    return " ".join(re.findall(r"[^\W_]+", ROLE.sub("fde", text).casefold()))


def subject_names(name):
    """An acronym can identify a topic without the rest of a longer goal title."""
    names = {normalized(name)}
    names.update(token.casefold() for token in ACRONYM.findall(name))
    if ROLE.search(name):
        names.add("fde")
    return names - {""}


def find_topic(query, goals):
    subject = normalized(query)
    exact = [g for g in goals if subject == normalized(g["name"])]
    matches = exact or [g for g in goals if subject in subject_names(g["name"])]
    if len(matches) == 1:
        return matches[0]
    if matches or ROLE.search(query):
        # An unassigned subject or ambiguous goal name can stand on its own.
        return {"name": query, "id": None, "intent": ""}
    return None


def screenshot_query(question):
    """Recognize explicit requests to browse screenshots, leaving factual questions with Ask."""
    text = " ".join(question.split()).strip(" .?!")
    command = r"(?:(?:can|could|would) you )?(?:please )?(?:show(?: me)?|list|find|display)"
    scope = r" (?:all )?(?:(?:the|my) )?(?:saved )?"
    patterns = (
        rf"(?:{command}|which|what){scope}screenshots (?:are )?(?:related to|about|on|for) (?:the topic (?:of )?)?(.+)",
        rf"{command}{scope}(.+) screenshots",
        rf"{command}{scope}((?:[\w'-]+ ){{0,6}}(?:diagrams?|charts?|photos?|pictures?|images?)(?: (?:with|of|showing) .+)?)",
    )
    for pattern in patterns:
        match = re.fullmatch(pattern, text, re.I)
        if match and len(match[1]) <= 300 and not re.search(r"\b(?:from|in|across|using) (?:my|the)\b", match[1], re.I):
            return match[1].strip('"“”')
    return None


def mentions(value, names):
    text = " " + normalized(value) + " "
    return any(" " + name + " " in text for name in names)


def direct_reason(row, goal, names, in_text):
    if goal["id"] and row["goal_id"] == goal["id"]:
        return "Linked to this " + goal["kind"]
    if in_text:
        return "Topic in screenshot text"
    fields = [
        ("title", row["title"]),
        ("note", row["why_saved"]), ("tags", " ".join(row["tags"])),
        ("filename", row["original_name"]), ("category", row["category"]),
    ]
    for label, value in fields:
        if mentions(value, names):
            return "Topic in " + label
    return None


def related_items(goal, rows, edges, topics):
    """Keep every direct source, then follow supported connections a bounded distance."""
    names = subject_names(goal["name"])
    focus = keywords(goal["name"])
    direct = {}
    mentions_in_ocr = set()
    docs = {}
    frequency = Counter()
    for row in rows:
        key = row["id"]
        text = row["extracted_text"]
        doc = {**row, "terms": keywords(text), "tokens": words(text)}
        docs[key] = doc
        frequency.update(doc["terms"])
        in_text = mentions(text, names)
        if in_text:
            mentions_in_ocr.add(key)
        reason = direct_reason(row, goal, names, in_text)
        if reason:
            direct[key] = {"kind": "direct", "reason": reason, "score": 1.0}

    # Prefer OCR anchors so adding a link to a broad reference sheet can't
    # redirect the topic graph. Use metadata as anchors if no OCR names it.
    sources = {key: docs[key] for key in direct if not mentions_in_ocr or key in mentions_in_ocr}
    results = {key: direct[key] for key in sources}
    examples = list(sources.values())
    scores = sorted((row["direct"] for row in rows if row["direct"] is not None
                     and math.isfinite(row["direct"])), reverse=True)
    for key, doc in docs.items():
        if key in results or not doc["terms"] or len(doc["tokens"]) < 4:
            continue
        # Treat every direct mention as an example, including unannotated OCR.
        # These are browsing results, so keep other captures of the same material.
        match = best_match(doc, goal, focus, examples, edges.get(key, {}), scores,
                           frequency, browsing=True)
        if match:
            example = match["example"]
            source = example["id"] if example else None
            score = edges.get(key, {}).get(source) if source else doc["direct"]
            results[key] = {"kind": "related", "reason": "Related to" if source else "Matches the topic",
                            "via": source, "similarity": score, "score": match["score"],
                            "excerpt": match["excerpt"], "terms": match["terms"]}

    expand_connections(results, sources, docs, edges, topics)

    # Metadata always adds the item itself, plus very close neighbors. Never
    # propagate those new links recursively through the topic map.
    extra = direct.keys() - sources.keys()
    if extra:
        for key in docs.keys() - results.keys():
            links = [(score, ref) for ref, score in edges.get(key, {}).items()
                     if ref in extra and score >= STRONG_EDGE]
            if links:
                score, via = max(links)
                results[key] = {"kind": "connected", "reason": "Similar to", "via": via,
                                "score": score, "similarity": score}
    results.update(direct)
    return topic_cards(results, docs, goal, focus)


def expand_connections(results, sources, docs, edges, topics):
    """Expand the initial matches without recursively following weak links."""
    primary = set(results)
    source_terms = set().union(*(doc["terms"] for doc in sources.values()))
    strong = set()
    support_terms = {key: docs[key]["terms"] & source_terms for key in primary}
    borderline = {}
    for key, doc in docs.items():
        if key in results:
            continue
        neighbors = edges.get(key, {})
        links = sorted(((similarity, ref) for ref, similarity in neighbors.items()
                        if ref in primary and similarity >= MIN_CONNECTION_SIMILARITY), reverse=True)
        if not links:
            continue
        score, via = links[0]
        corroborated = (len({docs[ref]["representative"] for _, ref in links}) >= 2
                        and any(ref in sources for _, ref in links))
        shared = doc["terms"] & source_terms
        evidence = {"kind": "connected", "reason": "Similar to", "via": via,
                    "score": score, "similarity": score, "terms": sorted(shared & docs[via]["terms"])[:3]}
        if corroborated or score >= STRONG_EDGE or (score >= EDGE_WITH_SHARED_TERM and shared):
            if score >= STRONG_EDGE:
                strong.add(key)
            results[key] = evidence
            support_terms[key] = shared
        elif shared:
            witnesses = defaultdict(set)
            for ref, value in neighbors.items():
                if ref in primary and value >= MIN_EXAMPLE_SIMILARITY:
                    for term in shared & docs[ref]["terms"]:
                        witnesses[term].add(docs[ref]["representative"])
            support_terms[key] = {term for term, ids in witnesses.items() if len(ids) >= 2}
            borderline[key] = evidence

    # Require independent evidence for the group. A member whose match
    # already depends on this group cannot corroborate its own source.
    # Repeat captures count once, but remain individually accessible.
    for topic in topics:
        originals = defaultdict(set)
        members = set(topic["members"])
        independent = {}
        for key in topic["members"]:
            evidence = results.get(key) or borderline.get(key)
            if not evidence or evidence.get("via") in members:
                continue
            independent[key] = support_terms.get(key, set())
            for term in independent[key]:
                originals[term].add(docs[key]["representative"])
        confirmed = {term for term, ids in originals.items() if len(ids) >= 2}
        if not confirmed:
            continue
        support = [key for key, terms in independent.items() if confirmed & terms]
        for key in support:
            if key in borderline:
                results[key] = borderline[key]
        for key in topic["members"]:
            if key in results:
                continue
            # Map groups can have peripheral items close to just one member.
            # Check the actual links to the supporting captures before admitting each peer.
            neighbors = edges.get(key, {})
            links = [(neighbors[ref], ref) for ref in support if neighbors.get(ref, 0) >= MIN_EXAMPLE_SIMILARITY]
            if not links:
                continue
            score, via = max(links)
            distinct = {docs[ref]["representative"] for _, ref in links}
            if score >= STRONG_EDGE or (score >= MIN_CONNECTION_SIMILARITY and len(distinct) >= 2):
                results[key] = {"kind": "connected", "reason": "In the same topic as",
                                "via": via, "topic": topic.get("title"), "score": score,
                                "similarity": score}

    # Stop after one strong extra link. No recursive expansion.
    for key, neighbors in edges.items():
        if key in results or key not in docs:
            continue
        links = [(score, ref) for ref, score in neighbors.items() if ref in strong and score >= STRONG_EDGE]
        if links:
            score, via = max(links)
            results[key] = {"kind": "connected", "reason": "Connected through", "via": via,
                            "score": score, "similarity": score}


def topic_cards(results, docs, goal, focus):
    order = {"direct": 0, "related": 1, "connected": 2}
    context = {field: goal[field] for field in ("id", "kind", "name")} if goal["id"] else None
    cards = []
    for key in sorted(results, key=lambda k: (order[results[k]["kind"]], -results[k]["score"], k)):
        row, match = docs[key], results[key]
        via = docs.get(match.get("via"))
        terms = row["terms"] & (via["terms"] if via else focus)
        text = row["extracted_text"]
        quote = match.get("excerpt")
        if not quote and text.strip():
            quote = supporting_excerpt(text, terms)
        cards.append({
            "id": key, "title": row["title"] or row["original_name"], "filename": row["original_name"],
            "excerpt": quote or "", "kind": match["kind"], "reason": match["reason"],
            "via": {"id": via["id"], "title": via["title"] or via["original_name"]} if via else None,
            "similarity": match.get("similarity"), "terms": match.get("terms", []),
            "linked": bool(goal["id"] and row["goal_id"] == goal["id"]),
            "goal_name": row["goal_name"], "topic": match.get("topic"),
            "goal": context, "rating": row.get("rating"), "applied_at": row.get("applied_at"),
            "snoozed_until": row.get("snoozed_until"),
        })
    return cards


def load_topic(goal):
    vector = embed(goal["name"])
    with connect() as connection:
        rows = connection.execute("""
            SELECT s.id::text, s.title, s.original_name, s.extracted_text, s.imported_at,
                   s.why_saved, s.category, s.tags, s.review_status, s.text_status, s.embedding_status,
                   s.goal_id::text, g.name AS goal_name, g.kind AS goal_kind, s.goal_linked_at,
                   s.embedding IS NOT NULL AS indexed,
                   1 - (s.embedding <=> %s::vector) AS direct,
                   r.rating, r.applied_at, r.open_count, r.first_shown_at, r.last_shown_at,
                   CASE WHEN r.snoozed_until > now() THEN r.snoozed_until END AS snoozed_until
            FROM screenshots s
            LEFT JOIN goals g ON g.id=s.goal_id
            LEFT JOIN goal_recommendations r ON r.screenshot_id=s.id AND r.goal_id=%s
            ORDER BY r.updated_at DESC NULLS LAST, s.id
        """, (vector, goal["id"])).fetchall()
        if goal["id"]:
            attach_outcomes(connection, rows, goal["id"])
        pairs = library_similarities(connection, MIN_EXAMPLE_SIMILARITY)
        now = connection.execute("SELECT now() AS current_time").fetchone()["current_time"]
    edges = defaultdict(dict)
    for pair in pairs:
        left, right = str(pair["source"]), str(pair["target"])
        if math.isfinite(pair["similarity"]):
            edges[left][right] = edges[right][left] = pair["similarity"]
    graph = build_topic_graph(rows, pairs, {})
    representatives = {node["id"]: node["representative_id"] for node in graph["nodes"]}
    for row in rows:
        row["representative"] = representatives[row["id"]]
    cards = related_items(goal, rows, edges, graph["topics"])
    return rows, cards, edges, now


def recommendations_for_goal(goal):
    rows, cards, edges, now = load_topic(goal)
    if goal["intent"]:
        vector = embed(f"{goal['name']} {goal['intent']}")
        with connect() as connection:
            scores = connection.execute("""
                SELECT id::text, 1 - (embedding <=> %s::vector) AS similarity FROM screenshots
            """, (vector,)).fetchall()
        by_id = {row["id"]: row["similarity"] for row in scores}
        rows = [{**row, "direct": by_id.get(row["id"])} for row in rows]
    suggestions = rank_suggestions(goal, rows, edges, now)
    return {
        **suggestions, "related": cards, "library_count": len(rows),
        "thresholds": {"example": MIN_EXAMPLE_SIMILARITY, "map": MIN_CONNECTION_SIMILARITY,
                       "strong": STRONG_EDGE},
    }


def topic_search(goal):
    rows, cards, _, _ = load_topic(goal)
    internal = {"direct", "indexed", "representative", "rating", "snoozed_until", "applied_at", "open_count", "outcome_signal",
                "first_shown_at", "last_shown_at", "goal_linked_at"}
    by_id = {row["id"]: {k: v for k, v in row.items() if k not in internal} for row in rows}
    return [{**by_id[card["id"]], "topic_match": card} for card in cards]
