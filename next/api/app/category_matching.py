"""Local category decisions. Computing a report never changes a screenshot."""

import math
import re
import uuid
from collections import defaultdict
from urllib.parse import urlsplit

from fastapi import HTTPException

from .category_confidence import LEVELS, calibrate, qualifies
from .config import OLLAMA_BASE_URL
from .services import MIN_CONNECTION_SIMILARITY, embed
from .topics import STOP, excerpt

UNSORTED = "Unsorted"
PROTECTED = {"confirmed", "category_confirmed"}
PROFILE_THRESHOLD = .55


def tokens(value):
    # Preserve terms such as FDE, C++ and C#. Handle common English plurals.
    for word in re.findall(r"[^\W_]+(?:\+\+|#)?", value.casefold()):
        if word.endswith("ies") and len(word) > 4 and word not in {"movies", "series", "cookies", "calories", "smoothies"}:
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is", "series", "news")):
            word = word[:-1]
        yield word


def terms(text):
    return {w for w in tokens(text) if len(w) >= 2 and w not in STOP and not w.isdecimal()}


def profile_vector(name, description, keywords):
    if urlsplit(OLLAMA_BASE_URL).hostname not in {"localhost", "127.0.0.1", "::1"}:
        return None
    return embed("\n".join(filter(None, [name, description, ", ".join(keywords)])))


def refresh_missing_profiles(db):
    rows = db.execute("""
        SELECT name, description, keywords FROM categories
        WHERE origin <> 'system' AND archived_at IS NULL AND profile_embedding IS NULL ORDER BY name
    """).fetchall()
    for row in rows:
        name, description, keywords = row["name"], row["description"], row["keywords"]
        vector = profile_vector(name, description, keywords)
        if vector is None:
            break  # Avoid repeating an offline model timeout for every category.
        db.execute("""
            UPDATE categories SET profile_embedding=%s
            WHERE name=%s AND description=%s AND keywords IS NOT DISTINCT FROM %s::text[]
              AND profile_embedding IS NULL
        """, (vector, name, description, keywords))


def prepare(category):
    return {
        **category,
        "label": terms(category["name"]),
        "description_terms": terms(category["description"]),
        "phrases": [(key, tuple(tokens(key))) for key in category["keywords"] if terms(key)],
    }


def document(fields):
    # Keep multi-word keywords inside a single field.
    parts = [" " + " ".join(tokens(s)) + " " for s in fields if s.strip()]
    return set(" ".join(parts).split()), parts


def word_evidence(category, doc):
    vocabulary, parts = doc
    label = category["label"]
    name_hits = label & vocabulary
    name_match = bool(label) and name_hits == label
    keyword_hits = []
    keyword_words = set()
    for key, phrase in category["phrases"]:
        if not phrase or not set(phrase) <= vocabulary:
            continue
        if len(phrase) > 1 and not any(" " + " ".join(phrase) + " " in part for part in parts):
            continue
        if set(phrase) - keyword_words:
            keyword_hits.append(key)
            keyword_words.update(phrase)
    description = (category["description_terms"] & vocabulary) - name_hits - keyword_words
    return name_match, name_hits, keyword_hits, keyword_words, description


def score_match(category, doc, similarity=0, positive=0, negative=0, visual=None,
                visual_profile=0, visual_positive=0, visual_negative=0):
    """Score the two evidence sources independently. Generated text alone stays provisional."""
    name_match, name_hits, keyword_hits, keyword_words, description = word_evidence(category, doc)
    # A category name and an identical keyword only supply one piece of evidence.
    hits = name_hits | keyword_words
    similar_example = positive >= MIN_CONNECTION_SIMILARITY
    similar_profile = similarity >= PROFILE_THRESHOLD
    text_match = (name_match or keyword_hits or len(name_hits) >= 2 or len(description) >= 2
                  or similar_example or similar_profile or (name_hits and description))
    visual_hits = set()
    if visual:
        _, v_name, _, v_words, _ = word_evidence(category, visual)
        visual_hits = v_name | v_words
    related_image = visual_positive >= MIN_CONNECTION_SIMILARITY
    visual_subject = visual_profile >= PROFILE_THRESHOLD
    if not (text_match or related_image or visual_subject or visual_hits):
        return None

    reasons = []
    if name_hits:
        reasons.append("Category words · " + ", ".join(sorted(name_hits)[:4]))
    if keyword_hits:
        reasons.append("Keywords · " + ", ".join(keyword_hits[:4]))
    if description:
        reasons.append("Description · " + ", ".join(sorted(description)[:3]))
    if similar_example:
        reasons.append(f"Similar to a confirmed example · {positive:.2f}")
    if similar_profile:
        reasons.append(f"Similar to category · {similarity:.2f}")
    if visual_hits:
        reasons.append("Visual context · " + ", ".join(sorted(visual_hits)[:4]))
    if related_image:
        reasons.append(f"Visual context resembles a confirmed example · {visual_positive:.2f}")
    if visual_subject:
        reasons.append(f"Visual context matches category · {visual_profile:.2f}")

    score = (.24 * min(3, len(hits)) + .12 * name_match + .085 * min(3, len(description))
             + (.21 + (positive - MIN_CONNECTION_SIMILARITY) * .8 if similar_example else 0)
             + (.16 + (similarity - PROFILE_THRESHOLD) * .7 if similar_profile else 0))
    # Bound the influence of a generated description. Repeating one OCR word
    # in a caption is insufficient proof for automatic filing.
    score += min(.38, .08 * len(visual_hits) + .13 * visual_subject + .21 * related_image)
    # One incidental keyword can also raise similarity to a profile containing
    # that same word. Require a second term or a close confirmed example.
    strong = (
        (len(hits) >= 2 and (name_match or len(keyword_hits) >= 2 or similar_profile))
        or (hits and (positive >= .74 or len(description) >= 2))
        or (positive >= .80 and similarity >= .62)
        or (similar_example and visual_positive >= .75)
        or (related_image and visual_hits and visual_subject and (similar_example or similar_profile))
        or (text_match and len(visual_hits - hits) >= 2 and visual_subject)
    )
    # Only the calibrated supported mode can relax the keyword + confirmed
    # example threshold. Never relax visual, ambiguity or rejection safeguards.
    supported = bool(hits and positive >= .70)
    # One negative example can prevent automatic filing of similar captures.
    # Stronger confirmed evidence can still keep them in the review queue.
    negative = max(negative, visual_negative)
    if negative >= MIN_CONNECTION_SIMILARITY:
        score -= min(.42, .16 + (negative - MIN_CONNECTION_SIMILARITY))
        if negative >= .80 and negative >= positive and len(hits) < 2:
            return None
        strong = supported = False
        reasons.append("Similar to a dismissed match · review first")
    if score <= 0:
        return None
    return {"category": category["name"], "score": score, "strong": bool(strong),
            "supported": supported, "reasons": reasons}


def candidates_for(row, profiles, evidence, rejected):
    doc = document([row["title"], row["extracted_text"], row["why_saved"], *row["tags"]])
    context = row.get("visual_context")
    visual = document([context["description"], *context["topics"]]) if context else None
    matches = []
    for category in profiles:
        name = category["name"]
        if name in rejected:
            continue
        result = score_match(category, doc, visual=visual, **evidence.get(name, {}))
        if result:
            matches.append(result)
    matches.sort(key=lambda m: (-m["score"], m["category"].casefold()))
    return matches


def rank(row, profiles, evidence, rejected, policies=None):
    matches = candidates_for(row, profiles, evidence, rejected)
    if not matches:
        return []
    best = matches[0]
    lead = best["score"] - matches[1]["score"] if len(matches) > 1 else math.inf
    level = (policies or {}).get(best["category"], {}).get("level", "standard")
    strong = qualifies(best, lead, level)
    if lead < LEVELS["standard"][1]:
        best["reasons"].append("Another category is nearly as close")
    elif strong != qualifies(best, lead, "standard"):
        best["reasons"].append("Supported by your past confirmations" if strong
                               else "Your past choices suggest reviewing this match")
    for i, match in enumerate(matches):
        match["primary"] = i == 0
        match["confidence"] = "strong" if strong and not i else "possible"
        del match["score"], match["strong"], match["supported"]
    return matches


def load_evidence(db, asset_id):
    # Include reviewed rows for replay, also during a single upload. The
    # s.id <> e.id join keeps either kind of example from matching itself.
    scores = defaultdict(lambda: defaultdict(dict))
    rows = db.execute("""
        WITH candidates AS (
            SELECT id, embedding, visual_embedding FROM screenshots s
            WHERE (embedding IS NOT NULL OR visual_embedding IS NOT NULL)
              AND (%s::uuid IS NULL OR id=%s OR review_status IN ('confirmed','category_confirmed')
                   OR EXISTS(SELECT FROM category_feedback f WHERE f.screenshot_id=s.id AND f.decision='rejected'))
        ), examples AS (
            SELECT id, category, embedding, visual_embedding, 'positive' AS signal FROM screenshots
            WHERE review_status IN ('confirmed','category_confirmed') AND category <> 'Unsorted'
            UNION ALL
            SELECT s.id, f.category, s.embedding, s.visual_embedding, 'negative' FROM screenshots s
            JOIN category_feedback f ON f.screenshot_id=s.id WHERE f.decision='rejected'
        )
        SELECT s.id::text, e.category, e.signal, max(1 - (s.embedding <=> e.embedding)) AS score,
               max(1 - (s.visual_embedding <=> e.visual_embedding)) AS visual_score
        FROM candidates s JOIN examples e ON s.id <> e.id
        GROUP BY s.id, e.category, e.signal
        UNION ALL
        SELECT s.id::text, c.name, 'similarity', 1 - (s.embedding <=> c.profile_embedding),
               1 - (s.visual_embedding <=> c.profile_embedding)
        FROM candidates s CROSS JOIN categories c WHERE c.profile_embedding IS NOT NULL
    """, (asset_id, asset_id)).fetchall()
    for row in rows:
        if row["score"] is not None and math.isfinite(row["score"]):
            scores[row["id"]][row["category"]][row["signal"]] = row["score"]
        if row["visual_score"] is not None and math.isfinite(row["visual_score"]):
            key = "visual_profile" if row["signal"] == "similarity" else "visual_" + row["signal"]
            scores[row["id"]][row["category"]][key] = row["visual_score"]
    return scores


def category_report(db, asset_id=None):
    categories = db.execute("""
        SELECT id::text, name, description, keywords, origin, auto_assign_since IS NOT NULL AS auto_assign,
               profile_embedding IS NOT NULL AS indexed
        FROM categories WHERE origin <> 'system' AND archived_at IS NULL ORDER BY lower(name), name
    """).fetchall()
    profiles = [prepare(c) for c in categories]
    scores = load_evidence(db, asset_id)
    rows = db.execute("""
        SELECT s.id::text, s.category, s.title, s.original_name, s.review_status, s.tags,
               s.extracted_text, s.why_saved, s.visual_context, s.embedding IS NOT NULL AS indexed,
               EXISTS(SELECT FROM categories c WHERE c.name=s.category AND c.archived_at IS NOT NULL) AS archived,
               ARRAY(SELECT f.category FROM category_feedback f
                     WHERE f.screenshot_id=s.id AND f.decision='rejected') AS rejected
        FROM screenshots s WHERE (%s::uuid IS NULL OR s.id=%s OR s.review_status IN ('confirmed','category_confirmed')
            OR EXISTS(SELECT FROM category_feedback f WHERE f.screenshot_id=s.id AND f.decision='rejected'))
        ORDER BY s.imported_at DESC, s.id
    """, (asset_id, asset_id)).fetchall()
    # Replay known choices without filtering out the answer the owner rejected.
    # Previously unseen images and provisional predictions never become labels.
    cases = (
        (row["category"] if row["review_status"] in PROTECTED else None, row["rejected"],
         candidates_for(row, profiles, scores[row["id"]], ()))
        for row in rows if not row["archived"] and (row["review_status"] in PROTECTED or row["rejected"])
    )
    policies = calibrate([c["name"] for c in categories], cases)
    for category in categories:
        category["confidence_policy"] = policies[category["name"]]
    if asset_id is not None:
        rows = [row for row in rows if row["id"] == str(asset_id)]
    matches = []
    protected = 0
    for row in rows:
        if row["review_status"] in PROTECTED:
            protected += 1
            continue
        if row["archived"]:
            continue
        for result in rank(row, profiles, scores[row["id"]], row["rejected"], policies):
            matches.append({
                **result, "id": row["id"], "current": row["category"],
                "title": row["title"] or row["original_name"],
                "excerpt": excerpt(row["extracted_text"], 160),
                "visual": row["visual_context"]["description"] if row["visual_context"] else "",
            })
    matches.sort(key=lambda item: item["confidence"] != "strong")
    return {"profiles": categories, "total": len(rows), "protected": protected, "matches": matches,
            "indexed": sum(r["indexed"] for r in rows)}


def auto_assign_new(db, asset_id):
    """Only an enabled category can file a new, still unassigned screenshot."""
    row = db.execute("""
        SELECT category, review_status FROM screenshots WHERE id=%s FOR UPDATE
    """, (asset_id,)).fetchone()
    if not row or row["category"] != UNSORTED or row["review_status"] != "needs_review":
        return row["category"] if row else UNSORTED
    matches = category_report(db, asset_id)["matches"]
    if matches and matches[0]["confidence"] == "strong":
        assigned = db.execute("""
            UPDATE screenshots s SET category=c.name, review_status='suggested'
            FROM categories c WHERE s.id=%s AND c.name=%s AND s.category='Unsorted'
               AND s.review_status='needs_review' AND c.archived_at IS NULL AND c.auto_assign_since <= s.imported_at
            RETURNING s.category
        """, (asset_id, matches[0]["category"])).fetchone()
        if assigned:
            return assigned["category"]
    return UNSORTED


def record_choice(db, asset_id, category, decision, previous=None, batch_id=None):
    db.execute("""
        INSERT INTO category_feedback
            (screenshot_id, category, decision, previous_category, previous_status, batch_id)
        VALUES (%s,%s,%s,%s,%s,%s)
        ON CONFLICT (screenshot_id, category) DO UPDATE SET decision=EXCLUDED.decision,
            previous_category=EXCLUDED.previous_category, previous_status=EXCLUDED.previous_status,
            batch_id=EXCLUDED.batch_id, updated_at=now()
    """, (asset_id, category, decision, previous and previous["category"],
          previous and previous["review_status"], batch_id))


def review_matches(db, items, action):
    """Only act on the exact pairs the owner saw. Recheck them after locking."""
    ids = [item.id for item in items]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Choose one category per screenshot.")
    rows = db.execute("""
        SELECT id, category, review_status FROM screenshots WHERE id=ANY(%s::uuid[]) ORDER BY id FOR UPDATE
    """, (ids,)).fetchall()
    previous = {r["id"]: r for r in rows}
    current = {(m["id"], m["category"]): m for m in category_report(db)["matches"]}
    batch_id = uuid.uuid4()
    for item in items:
        match = current.get((str(item.id), item.category))
        if (not match or match["current"] != item.current
                or (action == "accept_strong" and match["confidence"] != "strong")):
            raise HTTPException(409, "These matches have changed. Refresh the suggestions and try again.")
        row = previous[item.id]
        accepted = action != "reject"
        if accepted:
            db.execute("""
                UPDATE screenshots SET category=%s, review_status='category_confirmed' WHERE id=%s
            """, (item.category, item.id))
        elif row["category"] == item.category:
            db.execute("UPDATE screenshots SET category='Unsorted', review_status='needs_review' WHERE id=%s",
                       (item.id,))
        record_choice(db, item.id, item.category, "accepted" if accepted else "rejected", row, batch_id)
    return batch_id


def undo_review(db, batch_id):
    # Lock screenshots first, in the same order as review_matches. An intervening
    # save or decision on either device makes an old undo request stale.
    rows = db.execute("""
        SELECT s.id, s.category, s.review_status, f.category AS choice, f.decision,
               f.previous_category, f.previous_status FROM screenshots s
        JOIN category_feedback f ON f.screenshot_id=s.id WHERE f.batch_id=%s
        ORDER BY s.id FOR UPDATE OF s
    """, (batch_id,)).fetchall()
    if not rows:
        raise HTTPException(409, "This review has already changed.")
    for row in rows:
        if row["decision"] == "accepted":
            expected = (row["choice"], "category_confirmed")
        elif row["choice"] == row["previous_category"]:
            expected = (UNSORTED, "needs_review")
        else:
            expected = (row["previous_category"], row["previous_status"])
        if (row["category"], row["review_status"]) != expected:
            raise HTTPException(409, "A screenshot was edited after review. Its changes were preserved.")
        db.execute("UPDATE screenshots SET category=%s, review_status=%s WHERE id=%s",
                   (row["previous_category"], row["previous_status"], row["id"]))
    db.execute("DELETE FROM category_feedback WHERE batch_id=%s", (batch_id,))
    return len(rows)
