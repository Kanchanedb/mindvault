"""Propose recurring subjects from local screenshot evidence. Scans are read-only."""

import hashlib
import math
import re
from collections import Counter, defaultdict
from itertools import combinations

import requests
from fastapi import HTTPException
from pydantic import BaseModel, Field

from .local_chat import structured_chat
from .category_matching import PROTECTED, UNSORTED, terms
from .services import MIN_CONNECTION_SIMILARITY
from .topics import (caption, group_repeats, group_topics, library_similarities,
                     topic_terms, words)
from .vision import VisionUnavailable

MIN_GROUP = 3
# Ignore common screenshot controls, dates and OCR debris when naming a topic.
NOISE = set("""
www https http com org net jpg jpeg png img screen screenshot screenshots video home like likes
share view views followers following posted ago hours days minutes watch live send sign next
profile notification notifications linkedin facebook instagram cancelled message paste copy reply
save saved tab swipe menu media app phone search posts post comment comments link links promoted
january february march april may june july august september october november december
jan feb mar apr jun jul aug sep sept oct nov dec mon tue wed thu fri sat sun
the and not after before because there their about years year time still another thing
things other something everything through more much very try long too full where read shows
looking because large small before after building script rule better position based being
really always begin need people great good ready time without easy able include over back
together begin until previous next another thought different range value understand know
""".split())


def features(row):
    visual = row.get("visual_context") or {}
    values = [row["title"], row["extracted_text"], *row["tags"], *visual.get("topics", [])]
    vocabulary = set()
    for value in values:
        clean = re.sub(r"(?:@|https?://|www\.)\S+", " ", value, flags=re.I)
        for phrase in topic_terms(clean):
            if all(token not in NOISE and len(token) <= 24 and not token.startswith(("http", "www"))
                   for token in phrase.split()):
                vocabulary.add(phrase)
    return vocabulary


def neighborhoods(rows, pairs, vocabulary):
    edges = defaultdict(dict)
    for pair in pairs:
        a, b, score = str(pair["source"]), str(pair["target"]), float(pair["similarity"])
        if a in rows and b in rows and math.isfinite(score) and score >= MIN_CONNECTION_SIMILARITY:
            edges[a][b] = edges[b][a] = score

    # If an embedding is missing, look for repeated distinctive terms. One
    # generic keyword, or two tokens inside one phrase, is insufficient.
    index = defaultdict(list)
    for key in rows:
        for term in vocabulary[key]:
            if " " not in term:
                index[term].append(key)
    shared = Counter()
    for keys in index.values():
        if len(keys) <= max(6, len(rows) * .30):
            for a, b in combinations(keys, 2):
                if not (rows[a]["indexed"] and rows[b]["indexed"]):
                    shared[a, b] += 1
    for (a, b), count in shared.items():
        if count >= 3:
            edges[a][b] = edges[b][a] = min(.83, .60 + count * .025)

    # Collapse exact text copies even when OCR has no embedding, and use
    # the Map's near-duplicate test for scans with vectors.
    representatives = group_repeats(rows, edges)
    text_seen = set()
    distinct = []
    for key, rep in representatives.items():
        if key != rep:
            continue
        text = tuple(words(rows[key]["extracted_text"]))
        if text and text in text_seen:
            continue
        if text:
            text_seen.add(text)
        distinct.append(key)
    keep = set(distinct)
    graph = defaultdict(dict)
    for a in distinct:
        graph[a] = {b: s for b, s in edges[a].items() if b in keep}
    return group_topics(distinct, graph), graph


def common_terms(group, vocabulary, frequencies):
    counts = Counter(term for key in group for term in vocabulary[key])

    def weight(term):
        # Prefer a subject repeated across the group to a distinctive byline
        # on a few images. Keep informative phrases ahead of their components.
        phrase_bonus = 1.6 if " " in term and counts[term] * 2 >= len(group) else 1
        return counts[term] ** 1.35 * math.log1p(len(vocabulary) / frequencies[term]) * phrase_bonus
    candidates = [t for t, count in counts.items() if count >= max(2, math.ceil(.28 * len(group)))]
    ranked = sorted(candidates, key=lambda t: (-weight(t), t))
    chosen = []
    used = set()
    for candidate in ranked:
        tokens = set(candidate.split())
        if not used.intersection(tokens):
            chosen.append(candidate)
            used.update(tokens)
        if len(chosen) == 8:
            break
    return chosen, counts


def propose(screenshots, pairs, profiles, history=()):
    """Identify groups with a recurring subject and at least two editable examples."""
    rows = {str(r["id"]): r for r in screenshots if not r["archived"] and
            not (r["category"] == UNSORTED and r["review_status"] in PROTECTED)}
    if len(rows) < MIN_GROUP:
        return []
    vocabulary = {key: features(row) for key, row in rows.items()}
    frequencies = Counter(t for v in vocabulary.values() for t in v)
    existing = {frozenset(terms(label)) for p in profiles for label in [p["name"], *p["aliases"]]}
    groups, graph = neighborhoods(rows, pairs, vocabulary)
    proposals = []
    for group in groups:
        pending = sum(rows[k]["review_status"] not in PROTECTED for k in group)
        if len(group) < MIN_GROUP or pending < 2:
            continue
        filed = Counter(rows[k]["category"] for k in group if rows[k]["category"] != UNSORTED)
        if filed and max(filed.values()) >= .75 * len(group):
            continue
        popular, counts = common_terms(group, vocabulary, frequencies)
        if not popular or (len(popular) < 2 and " " not in popular[0]):
            continue
        # A short owner-provided title can be more useful than OCR vocabulary.
        order = sorted(group, key=lambda k: (-sum(graph[k].get(other, 0) for other in sorted(group)), k))
        label = next((rows[k]["title"].strip() for k in order
                      if 1 <= len(words(rows[k]["title"])) <= 4 and len(rows[k]["title"]) <= 50
                      and all(w in counts and counts[w] >= 2 for w in words(rows[k]["title"]))), "")
        if not label:
            label = popular[0] if " " in popular[0] else " & ".join(popular[:2])
            label = label.title()
        label_terms = frozenset(terms(label))
        if not label_terms or label_terms in existing or label.casefold() in {"unsorted", "all"}:
            continue
        leading = terms(" ".join(popular[:2]))
        if any(leading <= key or (len(key) >= 2 and key <= leading) for key in existing):
            continue
        # Reconcile choices by membership, surviving a renamed draft and small
        # shifts to the group as screenshots arrive. No raw text is stored.
        previous = [h for h in history if same_group(group, h["members"])]
        if any(h["created"] for h in previous):
            continue
        proposal_id = hashlib.sha256("|".join([*sorted(group), label, *popular, str(pending)]).encode()).hexdigest()
        proposals.append({
            "id": proposal_id, "name": label, "keywords": popular,
            "support": [counts[t] for t in popular], "eligible": pending,
            "hidden": bool(previous),
            "examples": [{"id": k, "title": caption(rows[k]), "category": rows[k]["category"],
                          "protected": rows[k]["review_status"] in PROTECTED} for k in order],
        })
    proposals.sort(key=lambda p: (-p["eligible"], -len(p["examples"]), p["name"].casefold(), p["id"]))
    unique = {}
    for proposal in proposals:
        unique.setdefault(frozenset(terms(proposal["name"])), proposal)
    return list(unique.values())


def same_group(current, saved):
    return len(current.intersection(saved)) >= max(2, math.ceil(.6 * min(len(current), len(saved))))


class TopicName(BaseModel):
    index: int
    name: str = Field(min_length=1, max_length=52)


class TopicNames(BaseModel):
    labels: list[TopicName] = Field(max_length=12)


def suggest_names(ideas, reserved):
    """Optional polish on demand. Only recurring terms go to the local chat model."""
    ideas = [p for p in ideas if not p["hidden"]][:12]
    if not ideas:
        return {}
    prompt = ("Return a category for each row. Use 2 to 3 of the words from the row in each label. "
              "Do not add new words. Exclude usernames and brands. Keep each index.")
    try:
        result = structured_chat([{"index": i, "keywords": idea["keywords"]} for i, idea in enumerate(ideas)],
                                 prompt, TopicNames)
    except (VisionUnavailable, requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        return {}
    taken = {frozenset(terms(label)) for label in [*reserved, "all", "unsorted"]}
    labels = {}
    for item in result.labels:
        if not 0 <= item.index < len(ideas):
            continue
        idea = ideas[item.index]
        name = " ".join(item.name.split())
        tokens = frozenset(terms(name))
        if (tokens in taken or len(tokens) < 2 or len(name.split()) > 5
                or not all(c.isalnum() or c in " &-+" for c in name)
                or not tokens.issubset(terms(" ".join(idea["keywords"])))):
            continue
        if any(tokens == terms(other["name"]) for other in ideas if other["id"] != idea["id"]):
            continue
        labels[idea["id"]] = name.title() if name.islower() else name
        taken.add(tokens)
    return labels


def discover(db):
    screenshots = db.execute("""
        SELECT s.id, s.title, s.original_name, s.category, s.review_status, s.tags,
               left(s.extracted_text, 8000) AS extracted_text, s.why_saved,
               s.visual_context, s.embedding IS NOT NULL AS indexed, c.archived_at IS NOT NULL AS archived
        FROM screenshots s JOIN categories c ON c.name=s.category ORDER BY s.id
    """).fetchall()
    profiles = db.execute("SELECT name, aliases FROM categories").fetchall()
    history = db.execute("""
        SELECT group_key, category_id IS NOT NULL AS created, array_agg(screenshot_id::text) AS members
        FROM category_discovery_members GROUP BY group_key, category_id
    """).fetchall()
    return {"items": propose(screenshots, library_similarities(db), profiles, history)}


def verify_discovery(db, key, restore=False):
    db.execute("LOCK TABLE category_discovery_members IN SHARE ROW EXCLUSIVE MODE")
    current = next((p for p in discover(db)["items"] if p["id"] == key), None)
    if not current or current["hidden"] != restore:
        raise HTTPException(409, "This topic changed. Refresh the category suggestions.")
    return [item["id"] for item in current["examples"]]


def remember(db, key, ids, category_id=None):
    db.execute("""
        INSERT INTO category_discovery_members(group_key, screenshot_id, category_id)
        SELECT %s, id, %s FROM unnest(%s::uuid[]) AS id
    """, (key, category_id, ids))


def change_visibility(db, key, restore):
    ids = verify_discovery(db, key, restore)
    if not restore:
        remember(db, key, ids)
        return
    hidden = db.execute("""
        SELECT group_key, array_agg(screenshot_id::text) AS members FROM category_discovery_members
        WHERE category_id IS NULL GROUP BY group_key
    """).fetchall()
    keys = [h["group_key"] for h in hidden if same_group(set(ids), h["members"])]
    db.execute("DELETE FROM category_discovery_members WHERE group_key=ANY(%s) AND category_id IS NULL", (keys,))
