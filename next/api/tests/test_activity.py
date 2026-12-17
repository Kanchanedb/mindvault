"""Exercise local activity and reminder state without touching the owner's database."""

import sqlite3
import unittest
from datetime import timedelta
from unittest.mock import AsyncMock

from fastapi import HTTPException, Request

from app import activity, main
from app.recommendations import update_recommendation


class LocalConnection(sqlite3.Connection):
    """Use seconds for the test clock and remove PostgreSQL row locks in memory."""

    def execute(self, sql, parameters=()):
        for lock in (" FOR KEY SHARE", " FOR SHARE", " FOR UPDATE"):
            sql = sql.replace(lock, "")
        params = [p.total_seconds() if isinstance(p, timedelta) else p for p in parameters]
        return super().execute(sql.replace("%s", "?"), params)


class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", factory=LocalConnection)
        self.addCleanup(self.db.close)
        self.db.row_factory = lambda cursor, row: dict(zip((c[0] for c in cursor.description), row))
        self.clock = 1_000_000
        self.db.create_function("now", 0, lambda: self.clock)
        self.db.executescript("""
            CREATE TABLE learning_preferences (singleton INTEGER, remember_opens INTEGER);
            INSERT INTO learning_preferences VALUES (1, 1);
            CREATE TABLE screenshots (id TEXT PRIMARY KEY, title TEXT, original_name TEXT);
            INSERT INTO screenshots VALUES ('s', '', 'first.png');
            CREATE TABLE goals (id TEXT PRIMARY KEY, name TEXT);
            INSERT INTO goals VALUES ('g', 'Garden');
            CREATE TABLE screenshot_activity (
                screenshot_id TEXT PRIMARY KEY, open_count INTEGER DEFAULT 0, last_opened_at INTEGER,
                first_shown_at INTEGER, last_shown_at INTEGER, rating TEXT, applied_at INTEGER,
                snoozed_until INTEGER, updated_at INTEGER
            );
            CREATE TABLE goal_recommendations (
                goal_id TEXT, screenshot_id TEXT, open_count INTEGER DEFAULT 0, last_opened_at INTEGER,
                rating TEXT, applied_at INTEGER, updated_at INTEGER, PRIMARY KEY(goal_id, screenshot_id)
            );
            CREATE TABLE feedback_events (
                id INTEGER PRIMARY KEY, screenshot_id TEXT, goal_id TEXT, action TEXT, created_at INTEGER
            );
        """)

    def test_pause_and_resume_only_count_deliberate_opens(self):
        self.assertTrue(activity.record_open(self.db, "s", "g"))
        activity.change_activity(self.db, "pause")
        self.assertFalse(activity.record_open(self.db, "s", "g"))
        activity.change_activity(self.db, "resume")
        self.clock += 50
        self.assertTrue(activity.record_open(self.db, "s"))
        global_state = activity.activity_summary(self.db)
        self.assertEqual(global_state["opens"], 2)
        self.assertEqual(global_state["last_opened_at"], self.clock)
        self.assertEqual(global_state["recent"], [])
        self.assertEqual(self.db.execute("SELECT open_count FROM goal_recommendations").fetchone()["open_count"], 1)

    def test_deleted_screenshot_or_goal_does_not_leave_a_partial_open(self):
        for asset, goal in (("gone", None), ("s", "gone")):
            with self.assertRaises(HTTPException) as error:
                activity.record_open(self.db, asset, goal)
            self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(activity.activity_summary(self.db)["opens"], 0)

    def test_clearing_history_preserves_choices_and_reminder_timers(self):
        activity.record_open(self.db, "s", "g")
        update_recommendation(self.db, "g", "s", "useful")
        activity.log_feedback(self.db, "s", "useful", "g")
        activity.update_briefing(self.db, "s", "applied")
        activity.update_briefing(self.db, "s", "snooze")
        state = activity.change_activity(self.db, "clear_opens")
        self.assertEqual(state["opens"], 0)
        self.assertIsNone(state["last_opened_at"])
        self.assertEqual([e["action"] for e in state["recent"]], ["snooze", "applied", "useful"])
        self.assertEqual(state["recent"][-1]["goal"], "Garden")
        self.assertEqual(state["recent"][-1]["title"], "first.png")
        self.assertFalse(activity.change_activity(self.db, "clear_log")["recent"])
        self.assertEqual(self.db.execute("SELECT rating, open_count, last_opened_at FROM goal_recommendations").fetchone(),
                         {"rating": "useful", "open_count": 0, "last_opened_at": None})
        row = self.db.execute("SELECT * FROM screenshot_activity").fetchone()
        self.assertEqual(row["applied_at"], self.clock)
        self.assertEqual(row["snoozed_until"], self.clock + 7 * 86400)

    def test_repeat_shown_does_not_extend_timer_or_make_a_rating(self):
        initial = self.clock
        for _ in range(2):
            activity.update_briefing(self.db, "s", "shown")
            self.clock += 3600
        row = self.db.execute("SELECT * FROM screenshot_activity").fetchone()
        self.assertEqual(row["first_shown_at"], initial)
        self.assertEqual(row["last_shown_at"], initial)
        self.assertIsNone(row["rating"])
        self.assertEqual(activity.activity_summary(self.db)["recent"], [])
        self.clock = initial + 7 * 86400
        activity.update_briefing(self.db, "s", "shown")
        row = self.db.execute("SELECT * FROM screenshot_activity").fetchone()
        self.assertEqual(row["first_shown_at"], initial)
        self.assertEqual(row["last_shown_at"], self.clock)

    def test_briefing_undo_does_not_overwrite_independent_choices(self):
        for action in ("shown", "useful", "snooze", "applied", "unsnooze", "clear_applied"):
            activity.update_briefing(self.db, "s", action)
        row = self.db.execute("SELECT * FROM screenshot_activity").fetchone()
        self.assertEqual(row["rating"], "useful")
        self.assertEqual(row["first_shown_at"], self.clock)
        for field in ("snoozed_until", "last_shown_at", "applied_at"):
            self.assertIsNone(row[field])


class PrivateRoutesTests(unittest.IsolatedAsyncioTestCase):
    async def test_access_requires_a_session(self):
        for method, path in (("GET", "analytics"), ("GET", "briefing"), ("PUT", "briefing/id"),
                             ("GET", "product-evolution"), ("GET", "categories/manage"),
                             ("GET", "categories/discovery"), ("PUT", "categories/discovery"),
                             ("POST", "categories/discovery/names"),
                             ("POST", "categories/suggest"), ("POST", "categories/id/manage"),
                             ("POST", "categories/merges/id/undo"),
                             ("GET", "activity"), ("PUT", "activity"), ("POST", "assets/id/opened")):
            request = Request({"type": "http", "method": method, "path": "/api/" + path, "headers": []})
            downstream = AsyncMock()
            result = await main.protect_local_api(request, downstream)
            self.assertEqual(result.status_code, 401)
            downstream.assert_not_called()
