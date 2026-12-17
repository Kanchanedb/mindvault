"""Goal-scoped suggestions from local OCR, links, feedback and repeated opens."""

import math
from collections import Counter
from datetime import timedelta

from .passages import passage_terms, select_passages
from .services import MIN_CONNECTION_SIMILARITY
from .topics import STOP, excerpt, similar_ocr, words


WEEK = timedelta(days=7)
DISPLAY_WINDOW = timedelta(days=1)
MIN_EXAMPLE_SIMILARITY = .57
# Keep general instructions in an intent or an OCR template from explaining a match.
COMMON = STOP | set("""
before after through back only over start need want trying working work take tell understand
give big thing things use help learn time useful save saved improve better goal project build real
""".split())


def keywords(text):
    return {word for word in words(text) if (len(word) >= 3 or word == "ai") and word not in COMMON}


def supporting_excerpt(text, terms):
    """Choose a contiguous OCR quote, preferring the part containing the matched terms."""
    passage = select_passages(text, " ".join(sorted(terms)), limit=1)[0]
    tokens = passage.split()
    starts = [0]
    if len(passage) > 220:
        if terms:
            starts.extend(max(0, i - 5) for i, token in enumerate(tokens) if terms.intersection(words(token)))
        else:
            # With a semantic match, prefer a legible portion over phone status bars.
            starts.extend(range(6, len(tokens), 6))
    windows = []
    for start in starts:
        window = excerpt(" ".join(tokens[start:]), 221)
        if len(window) > 220:
            window = window.rsplit(" ", 1)[0].rstrip()
        windows.append(window)
    return max(windows, key=lambda window: (len(keywords(window) & terms), sum(c.isalpha() for c in window)))


def repeat_capture(row, others):
    # This also catches duplicate text while the local embedding service is offline.
    return any(row["tokens"] == other["tokens"] or similar_ocr(row["pairs"], other["pairs"])
               for other in others)


def match_evidence(row, terms, similarity, frequency, example=None, strong_match=False):
    """Require evidence before any preference or timing can affect the result."""
    shared = row["terms"] & terms
    # A strong semantic match can use entirely different wording. For weaker
    # similarities, corroborate the connection within a single passage.
    semantic = similarity >= .80 or strong_match
    # An exact, repeated subject can support a single-word focus offline.
    single_subject = (not example and not similarity and len(terms) == len(shared) == 1
                      and row["tokens"].count(next(iter(shared))) >= 2)
    if not semantic and not single_subject and len(shared) < 2:
        return None
    quote = supporting_excerpt(row["extracted_text"], shared)
    overlaps = sorted(keywords(quote) & shared, key=lambda term: (frequency[term], term))
    # Singular and plural forms of one word don't establish two independent matches.
    matches = len(passage_terms(" ".join(overlaps)))
    if example:
        supported = similarity >= MIN_EXAMPLE_SIMILARITY and matches >= 2
        if similarity == 0:
            supported = matches >= 4
    else:
        supported = single_subject or matches >= 2 and (similarity >= .54 or matches >= len(terms) * .5)
    if not semantic and not supported:
        return None
    # Generic reference sheets can share many terms by chance.
    score = (similarity or .5) + .025 * min(3, matches) + .1 * matches / math.sqrt(len(row["terms"]))
    return {
        "excerpt": quote, "terms": overlaps[:3], "score": score,
        "example": {"id": example["id"], "title": example["title"] or example["original_name"]} if example else None,
    }


def attach_outcomes(db, rows, goal_id=None):
    """Only an owner's opt-in for this scope can affect future ranking."""
    results = db.execute("""
        SELECT DISTINCT ON (s.screenshot_id) s.screenshot_id::text AS id, a.outcome
        FROM action_sources s JOIN knowledge_actions a ON a.id=s.action_id
        WHERE a.goal_id IS NOT DISTINCT FROM %s::uuid AND a.status='completed' AND a.learn
        ORDER BY s.screenshot_id, a.reviewed_at DESC, a.id
    """, (goal_id,)).fetchall()
    signals = {row["id"]: row["outcome"] for row in results}
    for row in rows:
        row["outcome_signal"] = signals.get(row["id"])


def feedback_signal(row):
    return (row["rating"] or row.get("outcome_signal")
            or ("applied" if row.get("applied_at") else None)
            or ("opened" if (row.get("open_count") or 0) >= 2 else None))


def preference_effect(neighbors, signals):
    """Use one close example per side, prioritizing explicit feedback over opens."""
    strongest = {}
    for key, similarity in neighbors.items():
        signal = signals.get(key)
        if not signal or not math.isfinite(similarity) or similarity <= MIN_CONNECTION_SIMILARITY:
            continue
        side = "useful" if signal == "applied" else signal
        if side not in strongest or similarity > strongest[side][0]:
            strongest[side] = (similarity, key)
    if "useful" in strongest or "off_topic" in strongest:
        positive, positive_id = strongest.get("useful", (MIN_CONNECTION_SIMILARITY, None))
        negative, negative_id = strongest.get("off_topic", (MIN_CONNECTION_SIMILARITY, None))
        adjustment = max(-.06, min(.06, .3 * (positive - negative)))
        return adjustment, positive_id if adjustment > 0 else negative_id
    if "worked" in strongest or "didnt_work" in strongest:
        positive, positive_id = strongest.get("worked", (MIN_CONNECTION_SIMILARITY, None))
        negative, negative_id = strongest.get("didnt_work", (MIN_CONNECTION_SIMILARITY, None))
        adjustment = max(-.03, min(.03, .15 * (positive - negative)))
        return adjustment, positive_id if adjustment > 0 else negative_id
    if "opened" in strongest:
        similarity, key = strongest["opened"]
        return min(.01, .05 * (similarity - MIN_CONNECTION_SIMILARITY)), key
    return 0, None


def preference_adjustment(neighbors, ratings):
    return preference_effect(neighbors, ratings)[0]


def best_match(row, goal, focus, examples, neighbors, direct_scores, frequency, *, browsing=False):
    linked = not browsing and row["goal_id"] == goal["id"]
    direct = row["direct"] or 0
    if not math.isfinite(direct):
        direct = 0
    if linked and not goal["intent"]:
        return {"excerpt": supporting_excerpt(row["extracted_text"], focus),
                "score": direct, "terms": [], "example": None}
    if not browsing and not linked and repeat_capture(row, examples):
        return None

    # A clear outlier or a strong result near the best match can be
    # relevant without repeating the exact words of the goal.
    standout = len(direct_scores) >= 3 and direct >= .58 and direct >= direct_scores[1] + .02
    near_best = direct >= .72 and direct >= direct_scores[0] - .03
    match = match_evidence(row, focus, direct, frequency, strong_match=standout or near_best)
    # A specific intent narrows the scope of examples linked to a broad goal.
    if linked or (not browsing and goal["intent"] and direct < .56):
        return match
    for example in examples:
        if row.get("indexed") and example.get("indexed") and example["id"] not in neighbors:
            continue
        similarity = neighbors.get(example["id"], 0)
        related = match_evidence(row, example["terms"], similarity, frequency, example)
        if related and (not match or related["score"] > match["score"]):
            match = related
    return match


def rank_suggestions(goal, rows, similarities, now):
    """Return up to three distinct sources, reserving one place for an eligible revisit."""
    focus = keywords(goal["intent"] or goal["name"])
    # Compare with the whole pool, before hiding snoozed or previously seen
    # items. Dismissing the best match mustn't promote a weak runner-up.
    direct_scores = sorted((row["direct"] for row in rows if row["goal_id"] in (None, goal["id"])
                            and row["direct"] is not None and math.isfinite(row["direct"])), reverse=True)
    frequency = Counter()
    examples, hidden, candidates, history = [], [], [], []
    paused_until = []
    signals, sources = {}, {}
    for row in rows:
        key = row["id"]
        linked = row["goal_id"] == goal["id"]
        snoozed = row["snoozed_until"] and row["snoozed_until"] > now
        applied = row.get("applied_at")
        opens = row.get("open_count") or 0
        source = {"id": key, "title": row["title"] or row["original_name"]}
        if row["rating"] or snoozed or applied or opens >= 2:
            history.append({
                **source, "rating": row["rating"], "applied_at": applied, "open_count": opens,
                "snoozed_until": row["snoozed_until"] if snoozed else None,
            })
        # The join in load_topic scopes all interactions to this goal, including
        # responses on a related screenshot that happens to be filed elsewhere.
        if signal := feedback_signal(row):
            signals[key] = signal
            sources[key] = source
        if row["goal_id"] and not linked:
            continue
        tokens = words(row["extracted_text"])
        terms = keywords(row["extracted_text"])
        if len(tokens) < 4 or len(terms) < 2:
            continue
        row = {**row, "tokens": tokens, "pairs": set(zip(tokens, tokens[1:])), "terms": terms}
        frequency.update(row["terms"])
        if linked and row["rating"] != "off_topic":
            examples.append(row)
        shown = row["last_shown_at"]
        # Keep a visible card available for the first day, even on refresh.
        cooling = shown and DISPLAY_WINDOW <= now - shown < WEEK
        if snoozed or row["rating"] == "off_topic" or applied or cooling:
            hidden.append(row)
            if row["rating"] != "off_topic" and not applied:
                paused_until.append(row["snoozed_until"] if snoozed else shown + WEEK)
            continue
        if linked and now - (row["goal_linked_at"] or row["imported_at"]) < WEEK:
            continue
        candidates.append(row)

    # Preserve the original the owner saw or rated when another capture
    # would otherwise inherit that rating and outrank it.
    familiar = [row for row in candidates if not row["goal_id"] and (row["rating"] or row["first_shown_at"])]
    ranked = []
    for row in candidates:
        if repeat_capture(row, hidden):
            continue
        if not (row["goal_id"] or row["rating"] or row["first_shown_at"]) and repeat_capture(row, familiar):
            continue
        key = row["id"]
        neighbors = similarities.get(key, {})
        match = best_match(row, goal, focus, examples, neighbors, direct_scores, frequency)
        if not match:
            continue
        adjustment, source_id = preference_effect(neighbors, signals)
        score = match.pop("score") + adjustment
        influence = None
        if adjustment:
            influence = {"source": sources[source_id], "signal": signals[source_id],
                         "direction": "higher" if adjustment > 0 else "lower"}
        linked = row["goal_id"] == goal["id"]
        revisit = linked or bool(row["first_shown_at"] and now - row["first_shown_at"] >= WEEK)
        card = {
            **match, "id": key, "title": row["title"] or row["original_name"],
            "linked": linked, "rating": row["rating"], "revisit": revisit, "influence": influence,
            "saved_days": (now - row["imported_at"]).days,
        }
        ranked.append((score, row, card))

    ranked.sort(key=lambda entry: (-entry[0], entry[1]["id"]))
    revisit = next((entry for entry in ranked if entry[2]["revisit"]), None)
    selected = [revisit] if revisit else []
    for entry in ranked:
        if len(selected) == 3:
            break
        if not entry[2]["revisit"] and not repeat_capture(entry[1], [row for _, row, _ in selected]):
            selected.append(entry)
    selected.sort(key=lambda entry: -entry[0])
    return {"intent": goal["intent"], "items": [card for _, _, card in selected], "history": history,
            "paused_until": min(paused_until, default=None)}


def update_recommendation(connection, goal_id, asset_id, action):
    """Write one choice without overwriting another device's independent changes."""
    if action == "link":
        connection.execute("""
            UPDATE screenshots SET goal_id=%s, goal_linked_at=now()
            WHERE id=%s AND goal_id IS NULL
        """, (goal_id, asset_id))
    elif action == "unlink":
        connection.execute("""
            UPDATE screenshots SET goal_id=NULL, goal_linked_at=NULL
            WHERE id=%s AND goal_id=%s
        """, (asset_id, goal_id))
    elif action == "applied":
        connection.execute("""
            INSERT INTO goal_recommendations (goal_id, screenshot_id, applied_at)
            VALUES (%s, %s, now())
            ON CONFLICT (goal_id, screenshot_id) DO UPDATE
            SET applied_at=EXCLUDED.applied_at, updated_at=now()
            WHERE goal_recommendations.applied_at IS NULL
        """, (goal_id, asset_id))
    elif action == "clear_applied":
        connection.execute("""
            UPDATE goal_recommendations SET applied_at=NULL, updated_at=now()
            WHERE goal_id=%s AND screenshot_id=%s
        """, (goal_id, asset_id))
    elif action == "clear_opens":
        connection.execute("""
            UPDATE goal_recommendations SET open_count=0, last_opened_at=NULL, updated_at=now()
            WHERE goal_id=%s AND screenshot_id=%s
        """, (goal_id, asset_id))
    elif action == "shown":
        connection.execute("""
            INSERT INTO goal_recommendations (goal_id, screenshot_id, first_shown_at, last_shown_at)
            VALUES (%s, %s, now(), now())
            ON CONFLICT (goal_id, screenshot_id) DO UPDATE
            SET first_shown_at=COALESCE(goal_recommendations.first_shown_at, now()), last_shown_at=now()
            WHERE goal_recommendations.last_shown_at IS NULL OR goal_recommendations.last_shown_at <= now() - %s
        """, (goal_id, asset_id, WEEK))
    elif action == "snooze":
        connection.execute("""
            INSERT INTO goal_recommendations (goal_id, screenshot_id, snoozed_until)
            VALUES (%s, %s, now() + %s)
            ON CONFLICT (goal_id, screenshot_id) DO UPDATE
            SET snoozed_until=EXCLUDED.snoozed_until, updated_at=now()
            WHERE goal_recommendations.snoozed_until IS NULL OR goal_recommendations.snoozed_until <= now()
        """, (goal_id, asset_id, WEEK))
    elif action == "unsnooze":
        connection.execute("""
            UPDATE goal_recommendations SET snoozed_until=NULL, last_shown_at=NULL, updated_at=now()
            WHERE goal_id=%s AND screenshot_id=%s AND snoozed_until > now()
        """, (goal_id, asset_id))
    elif action in ("useful", "off_topic", "clear_rating"):
        rating = None if action == "clear_rating" else action
        connection.execute("""
            INSERT INTO goal_recommendations (goal_id, screenshot_id, rating)
            VALUES (%s, %s, %s)
            ON CONFLICT (goal_id, screenshot_id) DO UPDATE SET rating=EXCLUDED.rating, updated_at=now()
        """, (goal_id, asset_id, rating))
    else:
        raise ValueError("Unrecognized goal feedback action.")
