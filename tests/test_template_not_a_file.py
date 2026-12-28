"""A template path that exists but is not a file gets its own message."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from envguard.cli import main
from envguard.scanner import scan


def make(files: dict) -> Path:
    d = Path(tempfile.mkdtemp())
    for name, content in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return d


class TemplateNotAFileTests(unittest.TestCase):
    def setUp(self):
        self.root = make({"app.py": "os.getenv('API_KEY')\n"})
        (self.root / ".env.example").mkdir()

    def test_directory_is_reported_as_not_a_file(self):
        report = scan(self.root)
        messages = [f.message for f in report.findings]
        self.assertTrue(any("not a regular file" in m for m in messages))
        self.assertFalse(any("not found" in m for m in messages))

    def test_summary_does_not_print_an_empty_template_name(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["check", str(self.root)])
        self.assertNotIn("(read )", out.getvalue())

    def test_missing_template_still_says_not_found(self):
        empty = make({"app.py": "os.getenv('API_KEY')\n"})
        messages = [f.message for f in scan(empty).findings]
        self.assertTrue(any("not found" in m for m in messages))


if __name__ == "__main__":
    unittest.main()
