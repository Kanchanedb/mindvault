import unittest
from unittest.mock import patch

import requests

from app import ask, services
from eval.ask_quality import check_question, fixture_id, score_response


class AskScoringTests(unittest.TestCase):
    def test_only_explicit_absence_of_evidence_with_no_sources_passes(self):
        reply = {"answer": ask.NO_EVIDENCE, "sources": []}
        self.assertEqual(score_response(reply, None, ()), "abstained")
        self.assertEqual(score_response({**reply, "sources": [{}]}, None, ()), "mismatch")
        for text in ("There is enough information.", "I couldn't finish.", ""):
            self.assertEqual(score_response({**reply, "answer": text}, None, ()), "mismatch")

    def test_real_timeout_response_does_not_count_as_an_abstention(self):
        item = {"id": "other", "original_name": "other.png", "extracted_text": "Templates for project management."}
        with patch.object(ask.requests, "post", side_effect=requests.Timeout):
            reply = ask.answer_from_library("Which recipes did I save?", [item])
        self.assertEqual(reply["sources"], [])
        self.assertEqual(score_response(reply, None, ()), "service_error")

    def test_verification_failure_is_distinct_from_abstention(self):
        reply = {"answer": "I couldn't verify an answer against the saved text.", "sources": []}
        self.assertEqual(score_response(reply, None, ()), "verification_error")

    def test_supported_answer_needs_the_right_source_excerpt_and_citation(self):
        name = "conference.png"
        card = {"id": str(fixture_id(name)), "original_name": name, "citation_number": 2,
                "excerpt": "Team registration opens at eight in the morning."}
        reply = {"answer": "Registration opens at eight [2]", "sources": [card]}
        self.assertEqual(score_response(reply, name, ("eight",)), "supported")
        for change in ({"id": "unknown"}, {"original_name": "other"}, {"excerpt": "Bring your badge."},
                       {"citation_number": 1}):
            altered = {**reply, "sources": [{**card, **change}]}
            self.assertEqual(score_response(altered, name, ("eight",)), "mismatch")

    def test_embedding_failure_cannot_silently_turn_into_keyword_only_success(self):
        with patch.object(services, "keyword_search", return_value=[]), patch.object(services, "embed", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "embedding failed"):
                check_question("What is my flight confirmation code for Lisbon?", None, ())
