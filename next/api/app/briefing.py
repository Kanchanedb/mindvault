"""A small, stable daily selection from this Mac's library. No model calls."""

import math
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta

from .actions import action_list
from .database import connect
from .recommendations import (
    MIN_EXAMPLE_SIMILARITY, WEEK, attach_outcomes, feedback_signal, keywords, match_evidence, preference_adjustment,
    repeat_capture, supporting_excerpt,
)
from .services import MIN_CONNECTION_SIMILARITY
from .topic_search import STRONG_EDGE, mentions, subject_names
from .topics import caption, library_similarities, words


def _documents(rows):
    documents = {}
    for row in rows:
        tokens = words(row["extracted_text"])
        terms = keywords(row["extracted_text"])
        if len(tokens) >= 4 and len(terms) >= 2:
            documents[row["id"]] = {**row, "tokens": tokens, "terms": terms,
                                    "pairs": set(zip(tokens, tokens[1:]))}
    return documents


def _paused(row, now):
    return (row["rating"] == "off_topic" or row["applied_at"] is not None
            or any(t and t > now for t in (row["snoozed_until"], row["goal_snoozed_until"])))


def _recent(row, now):
    return any(t and now - t < WEEK for t in (row["last_shown_at"], row["goal_shown_at"]))


def _idle_days(row, now):
    last = max(t for t in (row["imported_at"], row["last_opened_at"], row["goal_linked_at"]) if t)
    return max(0, (now - last).days)


def _allowed_for_goal(row, goal_id):
    # A goal-specific rejection or completed item should not return as a
    # recommendation for that goal. It may still help with another one.
    return goal_id not in (row.get("excluded_goals") or ())


def _goal_terms(row, goal):
    """A distinctive name or multiple focus words together in a real passage."""
    subject = goal["intent"] or goal["name"]
    shared = row["terms"] & keywords(subject)
    if not goal["intent"] and mentions(row["extracted_text"], subject_names(subject)):
        return True
    if len(shared) == len(keywords(subject)) == 1:
        return row["tokens"].count(next(iter(shared))) >= 2
    if len(shared) < 2:
        return False
    return len(keywords(supporting_excerpt(row["extracted_text"], shared)) & shared) >= 2


def _pair_supported(row, other, score, *, for_goal=False):
    if not score or not math.isfinite(score) or repeat_capture(row, [other]):
        return False
    if for_goal:
        # Use the same one-passage evidence test as goal suggestions. No
        # frequency tie-breaker is needed when all we need is a yes/no.
        return match_evidence(row, other["terms"], score, Counter(), example=other) is not None
    shared = row["terms"] & other["terms"]
    return (score >= .80 or (score >= STRONG_EDGE and bool(shared))
            or (score >= MIN_CONNECTION_SIMILARITY and len(shared) >= 2))


def choose_items(docs, goals, pairs, now):
    """Select at most one forgotten item, goal match and supported pair."""
    edges = defaultdict(dict)
    for pair in pairs:
        a, b = str(pair["source"]), str(pair["target"])
        if a in docs and b in docs and math.isfinite(pair["similarity"]):
            edges[a][b] = edges[b][a] = pair["similarity"]
    signals = {}
    for key, row in docs.items():
        if signal := feedback_signal(row):
            signals[key] = signal
    hidden = [row for row in docs.values() if _paused(row, now) or _recent(row, now)]
    visible = {key: row for key, row in docs.items() if not repeat_capture(row, hidden)}
    choices = defaultdict(list)

    for key, row in visible.items():
        # A recently opened item can explain a connection, without becoming a reminder.
        if row["last_opened_at"] and now - row["last_opened_at"] < timedelta(days=1):
            continue
        nearby = edges[key]
        boost = preference_adjustment(nearby, signals)
        if row["rating"] == "useful":
            boost += .04
        age = _idle_days(row, now)
        if age >= WEEK.days:
            choices["revisit"].append((min(age, 120) / 600 + boost, key, None, None))
        if not row["goal_id"]:
            for goal in goals.values():
                if _allowed_for_goal(row, goal["id"]) and _goal_terms(row, goal):
                    choices["goal"].append((.9 + boost, key, None, goal["id"]))
        elif age >= WEEK.days and _allowed_for_goal(row, row["goal_id"]):
            choices["goal"].append((.8 + boost, key, None, row["goal_id"]))

        for other_id, similarity in nearby.items():
            other = visible.get(other_id)
            if not other:
                continue
            # Prefer an older item with a newer companion.
            score = similarity + boost
            if row["imported_at"] < other["imported_at"]:
                score += .01
            if (other["goal_id"] and not row["goal_id"]
                    and _allowed_for_goal(row, other["goal_id"])
                    and _allowed_for_goal(other, other["goal_id"])
                    and _pair_supported(row, other, similarity, for_goal=True)):
                choices["goal"].append((score, key, other_id, other["goal_id"]))
            if _pair_supported(row, other, similarity):
                choices["connection"].append((score, key, other_id, None))

    picks, used = [], []
    for kind in ("revisit", "goal", "connection"):
        for score, key, ref, goal in sorted(choices[kind], key=lambda c: (-c[0], c[1], c[2] or "", c[3] or "")):
            sources = [docs[key]] + ([docs[ref]] if ref else [])
            if any(repeat_capture(source, used) for source in sources):
                continue
            picks.append({"screenshot_id": key, "kind": kind, "related_id": ref,
                          "goal_id": goal, "similarity": edges[key].get(ref)})
            used.extend(sources)
            break
    return picks


def _card(pick, docs, goals, now):
    row = docs.get(pick["screenshot_id"])
    other = docs.get(pick["related_id"])
    goal = goals.get(pick["goal_id"])
    kind = pick["kind"]
    if not row or _paused(row, now) or (other and _paused(other, now)):
        return None
    text = row["extracted_text"]
    terms = set()
    if kind == "revisit":
        saved = (now - row["imported_at"]).days
        reason = f"Saved {saved} days ago"
        if row["last_opened_at"]:
            idle = (now - row["last_opened_at"]).days
            reason += f" · Last opened {idle} days ago" if idle >= 2 else " · Opened recently"
        else:
            reason += " · No opens recorded"
        if row["goal_id"] in goals:
            reason += " · Linked to " + goals[row["goal_id"]]["name"]
    elif kind == "goal":
        if not goal or not _allowed_for_goal(row, goal["id"]):
            return None
        if other:
            if other["goal_id"] != goal["id"] or not _allowed_for_goal(other, goal["id"]):
                return None
            reason = f"Related to a screenshot you linked to {goal['name']}."
        elif row["goal_id"] == goal["id"]:
            reason = f"You linked this to {goal['name']}."
        elif not row["goal_id"] and _goal_terms(row, goal):
            terms = keywords(goal["intent"] or goal["name"])
            reason = f"Matches your focus for {goal['name']}." if goal["intent"] else f"Matches {goal['name']}."
        else:
            return None
    else:
        if not other:
            return None
        reason = "These screenshots have similar text."
    if other:
        if not _pair_supported(row, other, pick["similarity"], for_goal=kind == "goal"):
            return None
        terms = row["terms"] & other["terms"]
        if kind == "connection" and terms:
            reason = "Both mention " + ", ".join(sorted(terms, key=lambda t: (-len(t), t))[:3]) + "."
    return {
        "id": row["id"], "kind": kind, "title": caption(row), "filename": row["original_name"],
        "goal_id": pick["goal_id"] or row["goal_id"],
        "excerpt": supporting_excerpt(text, terms), "reason": reason, "rating": row["rating"],
        "shown": bool(row["last_shown_at"] and now - row["last_shown_at"] < WEEK),
        "related": {"id": other["id"], "title": caption(other), "filename": other["original_name"],
                    "excerpt": supporting_excerpt(other["extracted_text"], terms)} if other else None,
    }


def _history(rows, now):
    history = []
    for row in rows:
        until = row["snoozed_until"]
        snoozed = until and until > now
        if row["rating"] or snoozed or row["applied_at"]:
            history.append({"id": row["id"], "title": caption(row), "rating": row["rating"],
                            "snoozed_until": until if snoozed else None, "applied_at": row["applied_at"]})
    return history


def daily_briefing():
    with connect() as db:
        # Serialize concurrent first visits from Safari and the Mac. The Mac's
        # local calendar determines the day even when PostgreSQL uses UTC.
        db.execute("SELECT pg_advisory_xact_lock(hashtext('mindvault.daily_briefing'))")
        now = db.execute("SELECT clock_timestamp() AS current_time").fetchone()["current_time"]
        today = now.astimezone().date()
        tomorrow = datetime.combine(today + timedelta(days=1), time.min).astimezone()
        db.execute("""
            DELETE FROM daily_briefing_items WHERE briefing_date <> %s
               OR (kind='connection' AND related_id IS NULL)
               OR (kind='goal' AND goal_id IS NULL)
        """, (today,))
        rows = db.execute("""
            SELECT s.id::text, s.original_name, s.title, s.extracted_text, s.imported_at,
                   s.goal_id::text, s.goal_linked_at, a.rating, a.snoozed_until, a.applied_at,
                   a.last_shown_at, a.last_opened_at, COALESCE(a.open_count, 0) AS open_count,
                   g.goal_shown_at, g.goal_snoozed_until, g.excluded_goals
            FROM screenshots s
            LEFT JOIN screenshot_activity a ON a.screenshot_id = s.id
            LEFT JOIN (
                SELECT screenshot_id, max(last_shown_at) AS goal_shown_at,
                       max(snoozed_until) AS goal_snoozed_until,
                       array_agg(goal_id::text) FILTER (
                           WHERE rating='off_topic' OR applied_at IS NOT NULL
                       ) AS excluded_goals
                FROM goal_recommendations GROUP BY screenshot_id
            ) g ON g.screenshot_id = s.id
            ORDER BY a.updated_at DESC NULLS LAST, s.id
            FOR KEY SHARE OF s
        """).fetchall()
        goals = {g["id"]: g for g in db.execute("SELECT id::text, name, intent FROM goals FOR KEY SHARE")}
        # Owner-scheduled reviews are independent of OCR, ranking and cooldowns.
        reviews = action_list(db, today, due_only=True)
        attach_outcomes(db, rows)
        docs = _documents(rows)
        picks = db.execute("""
            SELECT b.screenshot_id::text, b.kind, b.related_id::text, b.goal_id::text,
                   1 - (s.embedding <=> r.embedding) AS similarity
            FROM daily_briefing_items b JOIN screenshots s ON s.id = b.screenshot_id
            LEFT JOIN screenshots r ON r.id = b.related_id
            WHERE briefing_date = %s ORDER BY b.position
        """, (today,)).fetchall()
        if not picks and docs:
            pairs = library_similarities(db, MIN_EXAMPLE_SIMILARITY) if len(docs) > 1 else []
            picks = choose_items(docs, goals, pairs, now)
            for i, item in enumerate(picks):
                db.execute("""
                    INSERT INTO daily_briefing_items
                        (briefing_date, position, screenshot_id, kind, related_id, goal_id)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (today, i, item["screenshot_id"], item["kind"], item["related_id"], item["goal_id"]))

    items = [_card(pick, docs, goals, now) for pick in picks]
    return {"date": today, "next_day": tomorrow, "library_count": len(rows), "reviews": reviews,
            "items": [item for item in items if item], "history": _history(rows, now)}
