"""The text summary names the files it had to skip."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from envguard.cli import main
from envguard.scanner import MAX_FILE_BYTES


def run_text(args) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        main(args)
    return out.getvalue()


class SkippedSummaryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "app.py").write_text("os.getenv('A')\n", encoding="utf-8")
        (self.root / ".env.example").write_text("A=\n", encoding="utf-8")

    def test_a_skipped_file_is_named_in_the_summary(self):
        (self.root / "huge.py").write_text("#" * (MAX_FILE_BYTES + 1), encoding="utf-8")
        text = run_text(["check", str(self.root)])
        self.assertIn("1 file(s) too large to scan (huge.py)", text)

    def test_an_unreadable_file_is_named_in_the_summary(self):
        (self.root / "binary.py").write_bytes(b"\xff\xfe\x00bad")
        text = run_text(["check", str(self.root)])
        self.assertIn("1 file(s) could not be read (binary.py)", text)

    def test_a_clean_summary_has_no_parentheses(self):
        text = run_text(["check", str(self.root)])
        self.assertIn("2 files scanned", text)
        self.assertNotIn("too large", text)


if __name__ == "__main__":
    unittest.main()
