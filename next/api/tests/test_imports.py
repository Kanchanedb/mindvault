import asyncio
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException, UploadFile

from app import main


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.upload_dir = Path(self.temporary.name)
        self.connection = MagicMock()
        self.connection.__enter__.return_value = self.connection
        self.connection.execute.return_value.fetchone.return_value = None
        self.db_patch = patch.object(main, "connect", return_value=self.connection)
        self.db_patch.start()

    def tearDown(self):
        self.db_patch.stop()
        self.temporary.cleanup()

    def test_single_image_is_saved_and_locally_ocr_reviewed(self):
        png = b"\x89PNG\r\n\x1a\nfixture"
        with patch.object(main, "UPLOAD_DIR", self.upload_dir), \
             patch.object(main, "extract_text_with_status", return_value=("A readable test recipe", "Text extracted")), \
             patch.object(main, "auto_assign_new", return_value="Food & Recipes") as assign, \
             patch.object(main, "save_embedding") as embed:
            result = main.import_image(png, "fixture.png", "image/png")
        self.assertFalse(result["duplicate"])
        self.assertEqual(result["category"], "Food & Recipes")
        self.assertTrue((self.upload_dir / f"{result['id']}.png").is_file())
        embed.assert_called_once()
        assign.assert_called_once()

    def test_wrong_image_signature_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            main.import_image(b"not a png", "fixture.png", "image/png")
        self.assertEqual(error.exception.status_code, 400)

    def test_zip_import_skips_non_images_and_unsafe_paths(self):
        archive_bytes = io.BytesIO()
        with zipfile.ZipFile(archive_bytes, "w") as archive:
            archive.writestr("folder/fixture.png", b"png")
            archive.writestr("notes.txt", "skip")
            archive.writestr("../escape.png", b"skip")
        upload = UploadFile(filename="selected.zip", file=io.BytesIO(archive_bytes.getvalue()))
        with patch.object(main, "import_image", return_value={"id": "fixture", "duplicate": False}) as import_image:
            result = asyncio.run(main.import_zip(upload, why_saved="", goal_id=""))
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["skipped"], 2)
        self.assertEqual(import_image.call_args.args[1], "fixture.png")


if __name__ == "__main__":
    unittest.main()
