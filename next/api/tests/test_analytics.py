"""Run the analytics aggregates on isolated, in-memory data."""

import json
import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app.analytics import library_analytics


class FixtureConnection(sqlite3.Connection):
    """Adapt PostgreSQL parameter markers and UTC datetimes to SQLite."""

    def execute(self, sql, parameters=()):
        params = [p.isoformat() if isinstance(p, datetime) else p for p in parameters]
        return super().execute(sql.replace("%s", "?"), params)


class LibraryAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", factory=FixtureConnection)
        self.addCleanup(self.db.close)
        self.db.row_factory = lambda cursor, row: dict(zip((c[0] for c in cursor.description), row))
        self.db.executescript("""
            CREATE TABLE screenshots (
                id TEXT PRIMARY KEY, category TEXT, imported_at TEXT, extracted_text TEXT,
                embedding TEXT, review_status TEXT, why_saved TEXT, goal_id TEXT
            );
            CREATE TABLE goals (id TEXT PRIMARY KEY, name TEXT, kind TEXT, intent TEXT);
            CREATE TABLE knowledge_actions (
                id TEXT PRIMARY KEY, goal_id TEXT, status TEXT, origin TEXT,
                review_on TEXT, outcome TEXT, reviewed_at TEXT, result TEXT
            );
            CREATE TABLE action_sources (action_id TEXT, screenshot_id TEXT);
            CREATE TABLE category_feedback (screenshot_id TEXT, category TEXT, decision TEXT);
            CREATE TABLE screenshot_activity (
                screenshot_id TEXT PRIMARY KEY, open_count INTEGER, applied_at TEXT,
                first_shown_at TEXT, rating TEXT, snoozed_until TEXT
            );
            CREATE TABLE goal_recommendations (
                screenshot_id TEXT, goal_id TEXT, applied_at TEXT,
                first_shown_at TEXT, rating TEXT, snoozed_until TEXT
            );
        """)
        self.enterContext(patch("app.analytics.connect", return_value=self.db))
        self.recent = datetime.now(timezone.utc) - timedelta(days=1)
        self.old = self.recent - timedelta(days=10)

    def test_empty_library_has_both_feedback_scopes_and_no_sample(self):
        result = library_analytics()
        self.assertEqual(set(result["summary"].values()), {0})
        self.assertEqual(result["categories"], [])
        self.assertEqual(result["goals"], [])
        self.assertEqual(set(result["feedback"]), {"goals", "briefing"})
        for counts in result["feedback"].values():
            self.assertEqual(set(counts.values()), {0})

    def test_category_choices_are_separate_from_full_reviews(self):
        self.db.executescript("""
            INSERT INTO screenshots (id, category, review_status) VALUES
                ('a','Travel','category_confirmed'), ('b','Unsorted','confirmed'), ('c','Food','suggested');
            INSERT INTO category_feedback VALUES ('a','Travel','accepted'), ('a','Food','rejected');
        """)
        result = library_analytics()
        self.assertEqual(result['summary']['reviewed'], 1)
        self.assertEqual(result['categorization'], {'assigned': 2, 'protected': 2, 'accepted': 1, 'rejected': 1})

    def test_impact_counts_uses_once_despite_many_sources_and_keeps_free_text_private(self):
        self.db.executescript("""
            INSERT INTO screenshots (id, category) VALUES ('a','Travel'), ('b','Travel'), ('c','Work');
            INSERT INTO goals VALUES ('g','Visit clients','project','');
            INSERT INTO knowledge_actions VALUES
                ('1','g','completed','answer',NULL,'worked','2026-10-01','Private result'),
                ('2','g','pending_review','library','2020-01-01',NULL,NULL,''),
                ('3',NULL,'cancelled','library','2020-01-01',NULL,NULL,''),
                ('4',NULL,'open','briefing',NULL,NULL,NULL,'');
            INSERT INTO action_sources VALUES ('1','a'), ('1','b'), ('1','c'), ('2','a'), ('3','c');
        """)
        impact = library_analytics()["impact"]
        self.assertEqual(impact["totals"], {
            "created": 4, "in_progress": 1, "pending_review": 1, "done": 2, "cancelled": 1,
            "reviewed": 1, "worked": 1, "partial": 0, "didnt_work": 0, "due": 1, "sources_used": 3,
        })
        self.assertEqual({x["name"]: x["done"] for x in impact["categories"]}, {"Travel": 2, "Work": 1})
        self.assertEqual({x["name"]: x["worked"] for x in impact["goals"]}, {"Visit clients": 1, None: 0})
        self.assertEqual(impact["months"][0]["name"], "2026-10")
        self.assertNotIn("Private result", json.dumps(impact))

    def test_coverage_and_exact_link_counts_include_empty_projects(self):
        self.db.executescript("""
            INSERT INTO goals VALUES ('g', 'Garden', 'goal', 'private goal focus'),
                                     ('p', 'Work', 'project', ' ');
        """)
        self.db.execute("""
            INSERT INTO screenshots VALUES
                ('a', 'Food', %s, 'private OCR', 'private vector', 'confirmed', 'private note', 'g'),
                ('b', 'Food', %s, 'text', NULL, 'suggested', '', NULL),
                ('c', 'Unsorted', %s, '', NULL, 'needs_review', '  ', NULL)
        """, (self.recent, self.old, self.old))

        result = library_analytics()
        self.assertEqual(result["summary"], {
            "total": 3, "added_last_7_days": 1, "with_text": 2, "indexed": 1, "reviewed": 1,
            "without_notes": 2, "unlinked": 2, "opened": 0, "applied": 0,
        })
        self.assertEqual(result["categories"], [{"name": "Food", "count": 2}, {"name": "Unsorted", "count": 1}])
        self.assertEqual(result["goals"], [
            {"id": "g", "name": "Garden", "kind": "goal", "has_focus": True, "count": 1},
            {"id": "p", "name": "Work", "kind": "project", "has_focus": False, "count": 0},
        ])
        self.assertNotIn("private", json.dumps(result))

    def test_feedback_does_not_multiply_screenshots_or_count_unseen_votes_as_shown(self):
        self.db.executescript("""
            INSERT INTO screenshots (id, category) VALUES ('a', 'Food'), ('b', 'Food'), ('c', 'Food');
            INSERT INTO goals VALUES ('g', 'Garden', 'goal', ''), ('p', 'Work', 'project', '');
        """)
        self.db.execute("""
            INSERT INTO goal_recommendations VALUES
                ('a', 'g', %s, %s, 'useful', NULL),
                ('a', 'p', %s, %s, NULL, NULL),
                ('b', 'g', %s, NULL, 'useful', %s),
                ('c', 'g', NULL, %s, 'off_topic', %s)
        """, (self.old, self.old, self.old, self.old, self.old,
              self.recent + timedelta(days=3), self.old, self.old))
        self.db.execute("""
            INSERT INTO screenshot_activity VALUES
                ('a', 8, %s, %s, 'off_topic', NULL),
                ('b', 0, NULL, NULL, NULL, NULL)
        """, (self.recent, self.old))

        data = library_analytics()
        self.assertEqual(data["summary"]["total"], 3)
        self.assertEqual(data["summary"]["applied"], 2)
        self.assertEqual(data["summary"]["opened"], 1)
        self.assertEqual(data["feedback"]["goals"], {
            "shown": 3, "rated_shown": 2, "useful_shown": 1, "useful": 2, "off_topic": 1, "snoozed": 1,
        })
        self.assertEqual(data["feedback"]["briefing"], {
            "shown": 1, "rated_shown": 1, "useful_shown": 0, "useful": 0, "off_topic": 1, "snoozed": 0,
        })
