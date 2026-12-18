import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from app import human_evaluation as pilot


class PilotTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "evaluation"
        self.enterContext(patch.object(pilot, "PILOT_DIR", self.path))
        self.db = self.enterContext(patch.object(pilot, "connect"))
        self.pool = self.enterContext(patch.object(pilot, "_originals", return_value=(["a", "b"], "hash")))
        self.scorer = self.enterContext(patch.object(pilot.evaluation_ranking, "score"))

    def reject(self, status, action, body):
        with self.assertRaises(HTTPException) as error:
            action(body)
        self.assertEqual(error.exception.status_code, status)

    def write_all(self):
        for n in range(pilot.REQUIRED):
            view = pilot.progress()
            self.assertEqual(view["status"], "writing")
            self.assertEqual(view["written"], n)
            self.assertFalse(set(view) & {"query", "original_ids", "entries", "results"})
            self.pool.assert_not_called()
            self.db.assert_not_called()
            view = pilot.write_query(pilot.Search(revision=view["revision"], query=f"Private phrase {n}"))
        return view

    def test_query_first_resume_and_minimal_gallery(self):
        self.reject(409, pilot.label_query, pilot.Targets(revision="new", target_ids=["a"]))
        self.db.reset_mock()
        self.pool.reset_mock()
        view = self.write_all()
        self.assertEqual(view, pilot.progress())
        self.assertEqual(view["query"], "Private phrase 0")
        self.assertEqual(view["original_ids"], ["a", "b"])
        self.assertNotIn("Private phrase 1", json.dumps(view))
        self.assertEqual((self.path / "pilot.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o700)
        rev = view["revision"]
        self.reject(409, pilot.write_query, pilot.Search(revision=rev, query="extra"))
        self.reject(409, pilot.compare, pilot.Revision(revision=rev))
        for ids in [["alien"], ["a", "a"]]:
            self.reject(422, pilot.label_query, pilot.Targets(revision=rev, target_ids=ids))
        next_view = pilot.label_query(pilot.Targets(revision=rev, target_ids=["a", "b"]))
        self.assertEqual(next_view["query"], "Private phrase 1")
        self.assertNotIn("target_ids", next_view)
        self.reject(409, pilot.label_query, pilot.Targets(revision=rev, target_ids=[]))
        self.scorer.assert_not_called()

    def test_validation_and_duplicate_protection(self):
        for query in ["  ", "invalid\x00"]:
            self.reject(422, pilot.write_query, pilot.Search(revision="new", query=query))
        with self.assertRaises(ValidationError):
            pilot.Search(revision="new", query="query", target_ids=["a"])
        with self.assertRaises(ValidationError):
            pilot.Search(revision="new", query="z" * 501)
        view = pilot.write_query(pilot.Search(revision="new", query="two terms"))
        self.reject(409, pilot.write_query, pilot.Search(revision=view["revision"], query=" TWO   TERMS "))
        self.assertEqual(pilot.progress(), view)

    def test_two_tabs_cannot_double_submit(self):
        def submit(query):
            try:
                pilot.write_query(pilot.Search(revision="new", query=query))
                return 200
            except HTTPException as error:
                return error.status_code
        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertEqual(sorted(workers.map(submit, ["one", "two"])), [200, 409])
        self.assertEqual(pilot.progress()["written"], 1)

    def test_library_change_requires_relabeling_but_preserves_sealed_wording(self):
        first = self.write_all()
        view = pilot.label_query(pilot.Targets(revision=first["revision"], target_ids=["a"]))
        body = pilot.Revision(revision=view["revision"])
        self.reject(409, pilot.relabel, body)
        self.pool.return_value = (["a", "c"], "different")
        self.assertEqual(pilot.progress()["status"], "changed")
        self.reject(409, pilot.label_query, pilot.Targets(revision=view["revision"], target_ids=["a"]))
        restart = pilot.relabel(body)
        self.assertEqual(restart["original_ids"], ["a", "c"])
        self.assertEqual(restart["query"], first["query"])
        self.assertEqual(restart["written"], 12)
        self.assertEqual(restart["labeled"], 0)

    def test_no_feedback_until_locked_and_no_rescoring(self):
        view = self.write_all()
        for n in range(12):
            self.assertEqual(view["status"], "labeling")
            self.assertNotIn("results", view)
            view = pilot.label_query(pilot.Targets(revision=view["revision"], target_ids=["b"] if n else []))
        self.assertEqual(view["status"], "locked")
        self.scorer.assert_not_called()
        body = pilot.Revision(revision=view["revision"])
        self.pool.return_value = (["a"], "drift")
        self.reject(409, pilot.compare, body)
        self.scorer.assert_not_called()
        self.pool.return_value = (["a", "b"], "hash")
        self.scorer.side_effect = pilot.evaluation_ranking.EvaluationUnavailable
        self.reject(503, pilot.compare, body)
        self.assertEqual(pilot.progress(), view)
        self.scorer.side_effect = None
        self.scorer.return_value = {"library": {"improved": 1}}
        done = pilot.compare(body)
        self.assertEqual(done["status"], "complete")
        self.assertEqual(done["unidentified"], 1)
        self.assertEqual(done, pilot.progress())
        self.assertFalse(set(done) & {"query", "entries", "original_ids", "target_ids"})
        self.assertNotIn("Private phrase", json.dumps(done))
        self.reject(409, pilot.compare, pilot.Revision(revision=done["revision"]))
        self.reject(409, pilot.relabel, pilot.Revision(revision=done["revision"]))
        self.assertEqual(self.scorer.call_count, 2)
