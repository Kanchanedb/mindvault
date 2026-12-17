import re
import unittest

from app import main
from app.config import PROJECT_ROOT
from app.evolution import RECORD, timeline


class ProductEvolutionTests(unittest.TestCase):
    def test_chapters_are_complete_and_match_the_story_navigation(self):
        entries = main.product_evolution()["entries"]
        self.assertEqual([row["id"] for row in entries], [f"{n:02d}" for n in range(1, 8)])
        self.assertEqual([row["track"] for row in entries],
                         ["Capture", "Index", "Connect", "Ask", "Learn", "Apply", "Track"])
        for row in entries:
            with self.subTest(chapter=row["track"]):
                for field in ("title", "trigger", "decision", "trade-off", "evidence"):
                    self.assertTrue(row[field].strip())
                    self.assertNotIn("](", row[field])
                    self.assertNotIn("**", row[field])
        self.assertIn("OCR", entries[0]["decision"])
        self.assertIn("cite", entries[3]["decision"])

    def test_download_serves_only_the_public_guide(self):
        response = main.product_evolution(download=True)
        self.assertEqual(response.path, PROJECT_ROOT / "docs" / "product-journey.md")
        self.assertEqual(response.filename, "product-journey.md")
        self.assertEqual(response.media_type, "text/markdown")
        self.assertEqual(main.product_evolution(), timeline(response.path.read_text(encoding="utf-8")))

    def test_illustration_and_relative_links_resolve_in_the_repository(self):
        markdown = RECORD.read_text(encoding="utf-8")
        links = re.findall(r"\]\(([^)]+)\)", markdown)
        self.assertIn("../assets/product-journey.png", links)
        for link in links:
            if link.startswith(("#", "https://", "http://")):
                continue
            with self.subTest(link=link):
                path = (RECORD.parent / link.split("#", 1)[0]).resolve()
                self.assertTrue(path.is_relative_to(PROJECT_ROOT))
                self.assertTrue(path.is_file())

    def test_incomplete_chapters_and_unrelated_sections_are_excluded(self):
        result = timeline("""## Seven decisions
### 01 · Capture · Missing evidence

A question.

**Decision** A choice.

**Trade-off** A cost.

## Further reading
### 02 · Index · An unrelated heading

A question.

**Decision** A choice.

**Trade-off** A cost.

**Evidence** A test.
""")
        self.assertEqual(result["entries"], [])
        self.assertEqual(result["pending"], [])
