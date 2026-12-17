"""Local-only image analysis, failure handling and separation from saved text."""

import base64
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from app import main, vision


class LocalVisionTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.image = Path(tmp) / "image.png"
        self.image.write_bytes(b"test image")
        self.enterContext(patch.object(vision, "UPLOAD_DIR", Path(tmp)))
        self.enterContext(patch.object(vision, "OLLAMA_BASE_URL", "http://localhost:11434"))
        self.enterContext(patch.object(vision.shutil, "which", return_value=None))
        self.client = MagicMock()
        session = self.enterContext(patch.object(vision.requests, "Session"))
        session.return_value.__enter__.return_value = self.client
        self.info = MagicMock(status_code=200)
        self.info.json.return_value = {"capabilities": ["vision"]}
        self.answer = MagicMock(status_code=200)
        self.answer.json.return_value = {"response": json.dumps({
            "description": "A photo of a forest", "topics": ["trees", "trees"], "titles": [],
        })}
        self.client.post.side_effect = [self.info, self.answer]

    def test_local_no_redirects_and_no_proxy(self):
        result = vision.read_visual_context(self.image.name)
        self.assertEqual(result["topics"], ["trees"])
        self.assertEqual(result["model"], vision.MODEL)
        self.assertFalse(self.client.trust_env)
        check, generate = self.client.post.call_args_list
        self.assertNotIn("images", check.kwargs["json"])
        self.assertEqual(generate.args[0], "http://127.0.0.1:11434/api/generate")
        self.assertFalse(check.kwargs["allow_redirects"])
        self.assertFalse(generate.kwargs["allow_redirects"])
        self.assertEqual(base64.b64decode(generate.kwargs["json"]["images"][0]), b"test image")

    def test_remote_url_and_invalid_file_rejected(self):
        for url in ("https://host.example", "http://localhost@host.example", "http://localhost:11434/path"):
            with patch.object(vision, "OLLAMA_BASE_URL", url), self.assertRaises(vision.VisionUnavailable):
                vision.read_visual_context(self.image.name)
        with self.assertRaises(vision.VisionUnavailable):
            vision.read_visual_context("../not-an-original")
        self.client.post.assert_not_called()

    def test_remote_model_never_receives_an_image(self):
        self.info.json.return_value = {"capabilities": ["vision"], "remote_host": "https://example.org"}
        with self.assertRaises(vision.VisionUnavailable):
            vision.read_visual_context(self.image.name)
        self.assertEqual(self.client.post.call_count, 1)
        self.assertNotIn("images", self.client.post.call_args.kwargs["json"])

    def test_output_cannot_assign_categories_or_overwrite_ocr(self):
        self.answer.json.return_value = {"response": json.dumps({
            "description": "test", "topics": [], "titles": [], "category": "New", "extracted_text": "unsafe",
        })}
        with self.assertRaises(vision.VisionUnavailable):
            vision.read_visual_context(self.image.name)

    def test_truncated_output_is_rejected(self):
        self.answer.json.return_value["done_reason"] = "length"
        with self.assertRaises(vision.VisionUnavailable):
            vision.read_visual_context(self.image.name)


class VisionApiTests(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.db.__enter__.return_value = self.db
        self.enterContext(patch.object(main, "connect", return_value=self.db))
        self.db.execute.return_value.fetchone.return_value = {"stored_name": "img.png", "visual_context": None}
        self.asset = uuid.uuid4()
        self.assign = self.enterContext(patch.object(main, "auto_assign_new"))
        self.analyze = self.enterContext(patch.object(main, "read_visual_context", return_value={"description": "forest"}))
        self.enterContext(patch.object(main, "visual_vector", return_value=None))

    def test_manual_analysis_and_removal_leave_original_and_choices_intact(self):
        self.assertFalse(main.analyze_image(self.asset)["indexed"])
        main.remove_visual_context(self.asset)
        self.assign.assert_not_called()
        for call in self.db.execute.call_args_list:
            self.assertNotIn("extracted_text", call.args[0])
            self.assertNotIn("category", call.args[0])

    def test_upload_checks_eligibility_before_filing(self):
        main.analyze_image(self.asset, on_upload=True)
        self.assign.assert_called_once_with(self.db, self.asset)

    def test_offline_model_preserves_last_result(self):
        self.analyze.side_effect = vision.VisionUnavailable("Offline")
        with self.assertRaises(HTTPException) as error:
            main.analyze_image(self.asset)
        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(self.db.execute.call_count, 1)
        self.assign.assert_not_called()
