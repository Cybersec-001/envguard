import tempfile
import unittest
from pathlib import Path

from envguard.scanner import parse_env_file, parse_env_file_full, scan


def make(files: dict) -> Path:
    d = Path(tempfile.mkdtemp())
    for name, content in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return d


class DuplicateKeyTests(unittest.TestCase):
    """A key declared twice in the example file should produce one warning."""

    def test_parse_env_file_full_reports_duplicates(self):
        d = make({".env": "A=1\nB=2\nA=3\n"})
        mapping, dupes = parse_env_file_full(d / ".env")
        self.assertEqual(mapping, {"A": "3", "B": "2"})  # later value wins
        self.assertEqual(dupes, [("A", 3)])  # line of the repeat declaration

    def test_parse_env_file_behaviour_unchanged(self):
        d = make({".env": "A=1\nA=3\n"})
        self.assertEqual(parse_env_file(d / ".env"), {"A": "3"})

    def test_scan_warns_once_per_duplicate_key(self):
        d = make({
            ".env.example": "DB_URL=a\nDB_URL=b\nAPI_KEY=\nAPI_KEY=\n",
            "app.py": "import os\nos.getenv('DB_URL')\nos.getenv('API_KEY')\n",
        })
        report = scan(d)
        dup_findings = [f for f in report.findings if f.kind == "duplicate"]
        self.assertEqual(sorted(f.message.split(" ")[0] for f in dup_findings),
                         ["API_KEY", "DB_URL"])
        self.assertTrue(all(f.severity == "warning" for f in dup_findings))
        lines = {f.message.split(" ")[0]: f.line for f in dup_findings}
        self.assertEqual(lines, {"DB_URL": 2, "API_KEY": 4})  # repeat lines
        self.assertEqual(report.errors, 0)  # warnings do not fail the run

    def test_no_duplicates_no_findings(self):
        d = make({
            ".env.example": "DB_URL=a\nAPI_KEY=\n",
            "app.py": "import os\nos.getenv('DB_URL')\nos.getenv('API_KEY')\n",
        })
        report = scan(d)
        self.assertEqual([f for f in report.findings if f.kind == "duplicate"], [])


if __name__ == "__main__":
    unittest.main()
