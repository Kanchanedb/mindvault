"""Local-only activity. Viewing a thumbnail is never an open or a rating."""

from fastapi import HTTPException

from .recommendations import WEEK


def log_feedback(connection, asset_id, action, goal_id=None):
    # Keep explicit choices separate from aggregate counters. Read current
    # labels through the foreign keys rather than duplicating personal text.
    if action not in ("shown", "clear_opens"):
        connection.execute("""
            INSERT INTO feedback_events (screenshot_id, goal_id, action)
            VALUES (%s, %s, %s)
        """, (asset_id, goal_id, action))


def require_screenshot(connection, asset_id):
    if not connection.execute("SELECT id FROM screenshots WHERE id=%s FOR KEY SHARE", (asset_id,)).fetchone():
        raise HTTPException(404, "This screenshot is no longer available.")


def record_open(connection, asset_id, goal_id=None):
    # Clearing or pausing history takes an exclusive lock on the same row.
    if not connection.execute("SELECT remember_opens FROM learning_preferences FOR SHARE").fetchone()["remember_opens"]:
        return False
    require_screenshot(connection, asset_id)
    if goal_id and not connection.execute("SELECT id FROM goals WHERE id=%s FOR KEY SHARE", (goal_id,)).fetchone():
        raise HTTPException(404, "This goal or project is no longer available.")
    connection.execute("""
        INSERT INTO screenshot_activity (screenshot_id, open_count, last_opened_at)
        VALUES (%s, 1, now())
        ON CONFLICT (screenshot_id) DO UPDATE SET
            open_count=screenshot_activity.open_count+1, last_opened_at=now()
    """, (asset_id,))
    if goal_id:
        connection.execute("""
            INSERT INTO goal_recommendations (goal_id, screenshot_id, open_count, last_opened_at)
            VALUES (%s, %s, 1, now())
            ON CONFLICT (goal_id, screenshot_id) DO UPDATE SET
                open_count=goal_recommendations.open_count+1, last_opened_at=now()
        """, (goal_id, asset_id))
    return True


def update_briefing(connection, asset_id, action):
    require_screenshot(connection, asset_id)
    if action == "shown":
        connection.execute("""
            INSERT INTO screenshot_activity (screenshot_id, first_shown_at, last_shown_at)
            VALUES (%s, now(), now())
            ON CONFLICT (screenshot_id) DO UPDATE SET
                first_shown_at=COALESCE(screenshot_activity.first_shown_at, now()), last_shown_at=now()
            WHERE screenshot_activity.last_shown_at IS NULL OR screenshot_activity.last_shown_at <= now() - %s
        """, (asset_id, WEEK))
        return
    connection.execute("""
        INSERT INTO screenshot_activity (screenshot_id) VALUES (%s)
        ON CONFLICT (screenshot_id) DO NOTHING
    """, (asset_id,))
    if action in ("useful", "off_topic", "clear_rating"):
        rating = None if action == "clear_rating" else action
        connection.execute("""
            UPDATE screenshot_activity SET rating=%s, updated_at=now() WHERE screenshot_id=%s
        """, (rating, asset_id))
    elif action in ("applied", "clear_applied"):
        connection.execute("""
            UPDATE screenshot_activity SET applied_at=CASE WHEN %s THEN COALESCE(applied_at, now()) END,
                updated_at=now() WHERE screenshot_id=%s
        """, (action == "applied", asset_id))
    elif action == "snooze":
        connection.execute("""
            UPDATE screenshot_activity SET snoozed_until=now()+%s, updated_at=now()
            WHERE screenshot_id=%s AND (snoozed_until IS NULL OR snoozed_until<=now())
        """, (WEEK, asset_id))
    elif action == "unsnooze":
        connection.execute("""
            UPDATE screenshot_activity SET snoozed_until=NULL, last_shown_at=NULL, updated_at=now()
            WHERE screenshot_id=%s AND snoozed_until>now()
        """, (asset_id,))
    else:
        raise HTTPException(422, "Unknown briefing action.")
    log_feedback(connection, asset_id, action)


def activity_summary(connection):
    preferences = connection.execute("SELECT remember_opens FROM learning_preferences").fetchone()
    recent = connection.execute("""
        SELECT e.id, e.screenshot_id, e.action, e.created_at, g.name AS goal,
               COALESCE(NULLIF(s.title, ''), s.original_name) AS title
        FROM feedback_events e JOIN screenshots s ON s.id=e.screenshot_id
        LEFT JOIN goals g ON g.id=e.goal_id ORDER BY e.id DESC LIMIT 20
    """).fetchall()
    totals = connection.execute("""
        SELECT COALESCE(sum(open_count), 0) AS opens, max(last_opened_at) AS last_opened_at
        FROM screenshot_activity
    """).fetchone()
    return {**preferences, **totals, "recent": recent}


def change_activity(connection, action):
    if action in ("pause", "resume"):
        connection.execute("UPDATE learning_preferences SET remember_opens=%s", (action == "resume",))
    elif action == "clear_opens":
        connection.execute("SELECT singleton FROM learning_preferences FOR UPDATE").fetchone()
        connection.execute("UPDATE screenshot_activity SET open_count=0, last_opened_at=NULL WHERE open_count>0")
        connection.execute("UPDATE goal_recommendations SET open_count=0, last_opened_at=NULL WHERE open_count>0")
    elif action == "clear_log":
        connection.execute("DELETE FROM feedback_events")
    else:
        raise HTTPException(422, "Unknown activity setting.")
    return activity_summary(connection)
