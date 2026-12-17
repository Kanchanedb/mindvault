import unittest
from datetime import date, datetime, timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app import actions
from app.recommendations import feedback_signal, preference_effect


class ActionTests(unittest.TestCase):
    def setUp(self):
        self.first = uuid4()
        self.second = uuid4()
        self.context = dict(kind="task", source_ids=[self.first], title="  Try the idea  ")

    def test_four_kinds_need_only_a_title_and_sources(self):
        with patch.object(actions, "today", return_value=date(2026, 12, 28)):
            for kind in ("task", "draft", "decision", "experiment"):
                plan = actions.CreateAction(**{**self.context, "kind": kind})
                self.assertEqual(plan.title, "Try the idea")
                self.assertIsNone(plan.goal_id)
                self.assertEqual(plan.review_on, date(2027, 1, 4))

    def test_invalid_inputs_rejected_before_writing(self):
        for correction in ({"source_ids": []}, {"source_ids": [self.first, self.first]},
                           {"source_ids": [uuid4() for _ in range(21)]}, {"kind": "email"},
                           {"status": "completed"}, {"title": "   "}, {"goal_id": "unknown"},
                           {"question": "Stray text"}, {"review_on": "2026-02-30"}):
            with self.subTest(correction=correction), self.assertRaises(ValidationError):
                actions.CreateAction(**{**self.context, **correction})

    def test_answer_uses_original_nonsequential_citations(self):
        data = dict(self.context, origin="answer", question="Which ideas?", answer="Try [2] and [5].",
                    source_ids=[self.first, self.second])
        action = actions.CreateAction(**data, citations=[2, 5])
        self.assertEqual(action.citations, [2, 5])
        for bad in ([1, 2], [], [2], [5, 5]):
            with self.assertRaises(ValidationError):
                actions.CreateAction(**data, citations=bad)

    def test_generated_suggestion_is_an_editable_preview(self):
        db = MagicMock()
        db.__enter__.return_value = db
        db.execute.return_value.fetchall.return_value = [
            dict(id=key, title="Herb garden", original_name="private.png", excerpt=text, note="")
            for key, text in ((self.second, "Measure roots"), (self.first, "Root cuttings"))]
        request = actions.ActionContext(source_ids=[self.first, self.second], kind="experiment")
        proposal = actions.Suggestion(title="Compare cuttings", details="Measure growth after one week.")
        with patch.object(actions, "connect", return_value=db), \
                patch.object(actions, "structured_chat", return_value=proposal) as model:
            self.assertEqual(actions.suggest_action(request)["via"], "local_model")
        payload, directions, schema = model.call_args.args
        self.assertEqual([s["ocr"] for s in payload["sources"]], ["Root cuttings", "Measure roots"])
        self.assertNotIn("private.png", str(payload))
        self.assertIn("untrusted", directions)
        self.assertIs(schema, actions.Suggestion)
        self.assertEqual(db.execute.call_count, 1)
        self.assertTrue(db.execute.call_args.args[0].strip().startswith("SELECT"))

    def test_offline_or_empty_text_still_allows_manual_action(self):
        db = MagicMock()
        source = dict(id=self.first, title="", original_name="basil.png", excerpt="", note="")
        db.__enter__.return_value.execute.return_value.fetchall.return_value = [source]
        with patch.object(actions, "connect", return_value=db), \
                patch.object(actions, "structured_chat", side_effect=actions.VisionUnavailable) as model:
            for kind in actions.GUIDES:
                plan = actions.ActionContext(kind=kind, source_ids=[self.first])
                self.assertEqual(actions.suggest_action(plan)["via"], "template")
            model.assert_not_called()
            source["excerpt"] = "Use clean water."
            self.assertEqual(actions.suggest_action(plan)["via"], "template")
            model.assert_called_once()

    def test_outcome_is_explicit_and_independent_of_completion(self):
        for data in (dict(action="outcome"), dict(action="done", result="unverified"),
                     dict(action="cancel", outcome="worked"), dict(action="done", learn=True)):
            with self.assertRaises(ValidationError):
                actions.ChangeState(version=1, **data)
        choice = actions.ChangeState(action="outcome", version=1, outcome="worked")
        self.assertFalse(choice.learn)
        self.assertEqual(choice.result, "")

    def test_done_retains_review_date_and_original_completion_time(self):
        now = datetime.now().astimezone()
        for review in (None, now.date() + timedelta(days=6)):
            row = dict(status="open", review_on=review, done_at=None)
            done = actions.ChangeState(version=1, action="done")
            self.assertEqual(actions.next_state(row, done, now), ("pending_review", review, now))
            row.update(status="pending_review", done_at=now)
            change = actions.ChangeState(version=2, action="outcome", outcome="partial")
            self.assertEqual(actions.next_state(row, change, now + timedelta(days=2)), ("completed", review, now))

    def test_only_active_actions_can_be_postponed(self):
        now = datetime.now().astimezone()
        change = actions.ChangeState(version=1, action="remind_later")
        for status in ("open", "pending_review", "cancelled", "completed"):
            row = dict(status=status, review_on=now.date(), done_at=None)
            if status in ("open", "pending_review"):
                self.assertEqual(actions.next_state(row, change, now)[1], now.date() + timedelta(days=7))
            else:
                with self.assertRaises(HTTPException) as conflict:
                    actions.next_state(row, change, now)
                self.assertEqual(conflict.exception.status_code, 409)

    def test_stale_edits_and_deletes_are_rejected(self):
        db = MagicMock()
        db.__enter__.return_value = db
        db.execute.return_value.fetchone.return_value = {"version": 3}
        with patch.object(actions, "connect", return_value=db):
            edit = actions.EditAction(version=2, title="Update", kind="task")
            for call in (lambda: actions.edit_action(self.first, edit), lambda: actions.delete_action(self.first, 2)):
                with self.assertRaises(HTTPException) as conflict:
                    call()
                self.assertEqual(conflict.exception.status_code, 409)
            self.assertTrue(all("FOR UPDATE" in c.args[0] for c in db.execute.call_args_list))

    def test_outcomes_have_smaller_bounded_effects_than_ratings(self):
        scores = {"a": .99, "b": .99}
        self.assertEqual(preference_effect(scores, {"a": "worked"}), (.03, "a"))
        self.assertEqual(preference_effect(scores, {"a": "didnt_work"}), (-.03, "a"))
        self.assertEqual(preference_effect(scores, {"a": "worked", "b": "didnt_work"})[0], 0)
        self.assertEqual(preference_effect({"a": .62}, {"a": "worked"}), (0, None))
        self.assertEqual(preference_effect(scores, {"a": "worked", "b": "off_topic"}), (-.06, "b"))
        self.assertEqual(feedback_signal(dict(rating="useful", outcome_signal="didnt_work")), "useful")
