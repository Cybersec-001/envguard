"""Unused-variable warnings point at the line that declares them."""
import tempfile
import unittest
from pathlib import Path

from envguard.scanner import scan


def make(files: dict) -> Path:
    d = Path(tempfile.mkdtemp())
    for name, content in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return d


class UnusedLineNumberTests(unittest.TestCase):
    def test_the_finding_carries_the_declaration_line(self):
        d = make({
            ".env.example": "# database\nDATABASE_URL=postgres://localhost/app\n\n# never read\nORPHAN_KEY=1\n",
            "app.py": 'import os\nos.getenv("DATABASE_URL")\n',
        })
        unused = [f for f in scan(d).findings if f.kind == "unused"]
        self.assertEqual(len(unused), 1)
        self.assertEqual(unused[0].line, 5)  # the ORPHAN_KEY line
        self.assertEqual(unused[0].file, ".env.example")

    def test_export_prefix_and_duplicates_point_at_the_first_line(self):
        d = make({
            ".env.example": "export FIRST_KEY=1\nFIRST_KEY=2\n",
            "app.py": "print('nothing')\n",
        })
        unused = [f for f in scan(d).findings if f.kind == "unused"]
        self.assertEqual(len(unused), 1)
        self.assertEqual(unused[0].line, 1)
