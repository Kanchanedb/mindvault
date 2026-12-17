import tempfile
import unittest
from pathlib import Path

from check_evidence import check_cases, check_link


class EvidenceChecks(unittest.TestCase):
    def test_link_failures(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            path = root / 'guide.md'
            path.write_text('# Original heading\n')
            check_link(root, path, '#original-heading')
            check_link(root, path, 'guide.md#L1')
            for href in ['missing.md', '#renamed', 'guide.md#L2', '../']:
                with self.subTest(href=href), self.assertRaises(ValueError):
                    check_link(root, path, href)

    def test_missing_evidence_is_rejected(self):
        case = ('## 01\n\n**Why?**\n\nA choice.\n\n[Implementation](a) · [Test](b)\n\n'
                '**Result** One example.')
        self.assertEqual(check_cases(case), 1)
        for part in ['[Implementation]', '[Test]', '**Result**', 'Why?']:
            with self.subTest(part=part), self.assertRaises(ValueError):
                check_cases(case.replace(part, ''))
        with self.assertRaises(ValueError):
            check_cases(case + '\n' + case)
