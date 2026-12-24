"""CLI: the JSON summary a CI job reads, and the --ignore list forms."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from envguard.cli import main


def make(files: dict) -> Path:
    d = Path(tempfile.mkdtemp())
    for name, content in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return d


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(argv)
    return code, out.getvalue()


class JsonSummaryTests(unittest.TestCase):
    def test_json_reports_counts_and_the_template_name(self):
        d = make({".env.example": "USED=1\nORPHAN=2\n",
                  "app.py": 'import os\nos.getenv("USED")\n'})
        code, out = run(["check", str(d), "--json"])
        payload = json.loads(out)
        self.assertEqual(payload["example"], ".env.example")
        self.assertEqual(payload["used_vars"], 1)
        self.assertEqual(payload["declared_vars"], 2)
        self.assertEqual(payload["warnings"], 1)
        self.assertEqual(payload["errors"], 0)
        self.assertEqual(code, 0)


class IgnoreListTests(unittest.TestCase):
    def test_comma_separated_ignore(self):
        d = make({".env.example": "ONE=1\nTWO=2\n", "app.py": 'import os\nos.getenv("ONE")\n'})
        code, out = run(["check", str(d), "--ignore", "TWO"])
        self.assertEqual(code, 0)
        self.assertIn("0 warning(s)", out)

    def test_mixed_repeats_and_commas(self):
        d = make({".env.example": "A=1\nB=2\nC=3\n", "app.py": 'import os\nos.getenv("A")\n'})
        code, out = run(["check", str(d), "--ignore", "B", "--ignore", "C, D"])
        self.assertEqual(code, 0)
        self.assertIn("0 warning(s)", out)


class VersionFieldTests(unittest.TestCase):
    def test_the_json_summary_names_the_version(self):
        d = make({".env.example": "PORT=1\n", "app.py": 'import os\nos.getenv("PORT")\n'})
        code, out = run(["check", str(d), "--json"])
        payload = json.loads(out)
        from envguard import __version__
        self.assertEqual(payload["version"], __version__)


class TemplateFieldTests(unittest.TestCase):
    def test_the_json_summary_names_the_template_it_read(self):
        # A project shipping .env.sample instead of .env.example: the summary
        # has to say which file the declared variables came from.
        d = make({".env.sample": "PORT=1\n", "app.py": 'import os\nos.getenv("PORT")\n'})
        code, out = run(["check", str(d), "--json"])
        payload = json.loads(out)
        self.assertEqual(payload["template"], ".env.sample")
        self.assertEqual(payload["example"], ".env.example")
