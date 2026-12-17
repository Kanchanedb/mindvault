"""Read-only, whole-library counts. No screenshot or note content leaves PostgreSQL."""

from datetime import datetime, timedelta, timezone

from .database import connect


def action_impact(db, day):
    """Keep free text out of analytics. Count an action once per breakdown."""
    measures = """
        count(*) AS created,
        count(*) FILTER (WHERE a.status='open') AS in_progress,
        count(*) FILTER (WHERE a.status='pending_review') AS pending_review,
        count(*) FILTER (WHERE a.status IN ('pending_review','completed')) AS done,
        count(*) FILTER (WHERE a.status='cancelled') AS cancelled,
        count(a.outcome) AS reviewed,
        count(*) FILTER (WHERE a.outcome='worked') AS worked,
        count(*) FILTER (WHERE a.outcome='partial') AS partial,
        count(*) FILTER (WHERE a.outcome='didnt_work') AS didnt_work
    """
    totals = db.execute(f"""
        SELECT {measures},
            count(*) FILTER (WHERE a.status IN ('open','pending_review') AND a.review_on <= %s) AS due,
            (SELECT count(DISTINCT src.screenshot_id) FROM action_sources src
             JOIN knowledge_actions used ON used.id=src.action_id
             WHERE used.status IN ('pending_review','completed')) AS sources_used
        FROM knowledge_actions a
    """, (day.isoformat(),)).fetchone()
    goals = db.execute(f"""
        SELECT g.name, g.kind, {measures} FROM knowledge_actions a LEFT JOIN goals g ON g.id=a.goal_id
        GROUP BY g.id, g.name, g.kind ORDER BY count(*) DESC, g.name, g.kind
    """).fetchall()
    categories = db.execute(f"""
        SELECT c.category AS name, {measures} FROM knowledge_actions a JOIN (
            SELECT DISTINCT src.action_id, s.category FROM action_sources src
            JOIN screenshots s ON s.id=src.screenshot_id
        ) c ON c.action_id=a.id GROUP BY c.category ORDER BY count(*) DESC, c.category
    """).fetchall()
    origins = db.execute(f"""
        SELECT a.origin AS name, {measures} FROM knowledge_actions a
        GROUP BY a.origin ORDER BY count(*) DESC, a.origin
    """).fetchall()
    months = db.execute(f"""
        SELECT substring(CAST(a.reviewed_at AS text), 1, 7) AS name, {measures}
        FROM knowledge_actions a WHERE a.reviewed_at IS NOT NULL
        GROUP BY 1 ORDER BY 1 DESC LIMIT 6
    """).fetchall()
    return {"totals": totals, "goals": goals, "categories": categories, "origins": origins, "months": months}


def library_analytics():
    now = datetime.now(timezone.utc)
    with connect() as db:
        impact = action_impact(db, now.astimezone().date())
        # A screenshot can be applied to several goals and the briefing. Count
        # it only once, without multiplying the other totals by its goal count.
        summary = db.execute("""
            SELECT count(*) AS total,
                   count(*) FILTER (WHERE s.imported_at BETWEEN %s AND %s) AS added_last_7_days,
                   count(*) FILTER (WHERE trim(s.extracted_text) <> '') AS with_text,
                   count(*) FILTER (WHERE s.embedding IS NOT NULL) AS indexed,
                   count(*) FILTER (WHERE s.review_status = 'confirmed') AS reviewed,
                   count(*) FILTER (WHERE trim(s.why_saved) = '') AS without_notes,
                   count(*) FILTER (WHERE s.goal_id IS NULL) AS unlinked,
                   count(*) FILTER (WHERE a.open_count > 0) AS opened,
                   count(*) FILTER (WHERE a.applied_at IS NOT NULL OR s.id IN (
                       SELECT screenshot_id FROM goal_recommendations WHERE applied_at IS NOT NULL
                   )) AS applied
            FROM screenshots s LEFT JOIN screenshot_activity a ON a.screenshot_id = s.id
        """, (now - timedelta(days=7), now)).fetchone()

        categories = db.execute("""
            SELECT category AS name, count(*) AS count
            FROM screenshots
            GROUP BY category ORDER BY count(*) DESC, lower(category), category
        """).fetchall()

        categorization = db.execute("""
            SELECT count(*) FILTER (WHERE category <> 'Unsorted') AS assigned,
                   count(*) FILTER (WHERE review_status IN ('confirmed','category_confirmed')) AS protected,
                   (SELECT count(*) FROM category_feedback WHERE decision='accepted') AS accepted,
                   (SELECT count(*) FROM category_feedback WHERE decision='rejected') AS rejected
            FROM screenshots
        """).fetchone()

        goals = db.execute("""
            SELECT CAST(g.id AS text) AS id, g.name, g.kind, trim(g.intent) <> '' AS has_focus,
                   count(s.id) AS count
            FROM goals g LEFT JOIN screenshots s ON s.goal_id = g.id
            GROUP BY g.id, g.name, g.kind, g.intent
            ORDER BY count(s.id) DESC, lower(g.name), g.kind, g.id
        """).fetchall()

        # All related accepts feedback even on items never shown in Suggestions.
        # Keep those votes in the totals, outside the shown-and-rated sample.
        feedback = db.execute("""
            WITH scopes(scope) AS (VALUES ('goals'), ('briefing')),
            activity AS (
                SELECT 'goals' AS scope, first_shown_at, rating, snoozed_until
                FROM goal_recommendations
                UNION ALL
                SELECT 'briefing', first_shown_at, rating, snoozed_until
                FROM screenshot_activity
            )
            SELECT scope,
                   count(first_shown_at) AS shown,
                   count(rating) FILTER (WHERE first_shown_at IS NOT NULL) AS rated_shown,
                   count(first_shown_at) FILTER (WHERE rating = 'useful') AS useful_shown,
                   count(*) FILTER (WHERE rating = 'useful') AS useful,
                   count(*) FILTER (WHERE rating = 'off_topic') AS off_topic,
                   count(*) FILTER (WHERE snoozed_until > %s) AS snoozed
            FROM scopes LEFT JOIN activity USING (scope)
            GROUP BY scope
        """, (now,)).fetchall()

    return {
        "impact": impact,
        "summary": summary,
        "categories": categories,
        "categorization": categorization,
        "goals": goals,
        "feedback": {row["scope"]: {k: v for k, v in row.items() if k != "scope"} for row in feedback},
    }
