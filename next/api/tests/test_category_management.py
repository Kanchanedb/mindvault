import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from app import category_enrichment as enrichment, local_chat, category_management as management, main


class ManagementTests(unittest.TestCase):
    def test_name_guard_applies_to_rename_and_create(self):
        for name in [" ", "Unsorted", "All", "__add_new__", "bad\nname", "X" * 81]:
            with self.assertRaises(HTTPException):
                management.valid_name(name)
        self.assertEqual(management.valid_name("  Fall trips "), "Fall trips")

    def test_merge_preview_counts_conflicts_and_stale_decisions(self):
        state = {
            "source": "A", "target": "B",
            "assignments": [["a", "A", "confirmed"], ["b", "A", "suggested"], ["c", "B", "confirmed"]],
            "feedback": [{"screenshot_id": "a", "category": "B", "decision": "rejected"},
                         {"screenshot_id": "a", "category": "A", "decision": "accepted"}],
        }
        preview = management.preview_merge(state)
        self.assertEqual((preview["moving"], preview["confirmed"], preview["filed_after"], preview["conflicts"]),
                         (2, 1, 3, 1))
        state["assignments"][1][2] = "confirmed"
        self.assertNotEqual(preview["preview"], management.fingerprint(state))

    def test_archive_only_in_browse_list(self):
        db = MagicMock()
        db.__enter__.return_value = db
        db.execute.return_value.fetchall.return_value = [
            {"name": "Trip", "archived": False}, {"name": "Old project", "archived": True}]
        with patch.object(main, "connect", return_value=db):
            self.assertEqual(main.list_categories(), {"items": ["Trip"], "archived": ["Old project"]})


class EnrichmentTests(unittest.TestCase):
    def setUp(self):
        self.request = main.CreateCategory(name="Gardening", keywords=["soil"])
        self.rows = [{"id": str(i), "title": "", "original_name": "phone.png",
                      "excerpt": "Basil seedlings", "topics": ["herbs"], "tags": [],
                      "why_saved": "private note"} for i in (1, 2)]

    def test_return_draft_only_and_normalize(self):
        answer = enrichment.RuleDraft(description="Gardening guides.", keywords=[
            "soil", "Gardening", "seeds", "SEEDS", "potting mix", "bad,term", "owner@example.org",
        ])
        with patch.object(enrichment, "local_draft", return_value=answer) as generate:
            result = enrichment.draft_rules(self.request, self.rows)
        self.assertEqual(result["keywords"], ["seeds", "potting mix"])
        self.assertEqual(len(result["examples"]), 2)
        self.assertEqual(self.request.keywords, ["soil"])
        self.assertNotIn("private note", str(generate.call_args))
        self.assertNotIn("phone.png", str(generate.call_args))

    def test_offline_uses_only_recurring_terms_or_allows_manual_entry(self):
        self.rows[0]["excerpt"] += " tomato"
        with patch.object(enrichment, "local_draft", side_effect=enrichment.VisionUnavailable()):
            result = enrichment.draft_rules(self.request, self.rows)
            self.assertEqual(result["source"], "recurring_terms")
            self.assertEqual(result["description"], "")
            self.assertIn("basil", result["keywords"])
            self.assertNotIn("tomato", result["keywords"])
            with self.assertRaises(HTTPException) as err:
                enrichment.draft_rules(self.request, [])
            self.assertEqual(err.exception.status_code, 503)

    def test_cloud_model_and_redirect_receive_no_context(self):
        with patch.object(local_chat, "OLLAMA_CHAT_MODEL", "example:cloud"), \
             patch.object(local_chat.requests, "Session") as session, self.assertRaises(enrichment.VisionUnavailable):
            enrichment.local_draft({"category": "Private"})
        session.assert_not_called()
        for status, info in ((302, {}), (200, {"remote_host": "example.org"})):
            with patch.object(local_chat, "OLLAMA_CHAT_MODEL", "local"), \
                 patch.object(local_chat.requests, "Session") as session, self.assertRaises(enrichment.VisionUnavailable):
                client = session.return_value.__enter__.return_value
                client.post.return_value.status_code = status
                client.post.return_value.json.return_value = info
                enrichment.local_draft({"category": "Private"})
            self.assertFalse(client.trust_env)
            self.assertFalse(client.post.call_args.kwargs["allow_redirects"])
            self.assertEqual(client.post.call_count, 1)
            self.assertNotIn("Private", str(client.post.call_args))
