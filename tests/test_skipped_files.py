import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from envguard import scanner
from envguard.cli import main
from envguard.scanner import scan


def make(files: dict) -> Path:
    d = Path(tempfile.mkdtemp())
    for name, content in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return d


class SkippedFileTests(unittest.TestCase):
    """A file too big to read is reported, not passed over in silence."""

    def test_oversized_file_is_counted(self):
        d = make({".env.example": "", "bundle.js": "X" * (scanner.MAX_FILE_BYTES + 1)})
        report = scan(d)
        self.assertEqual(report.skipped_large, 1)
        self.assertEqual(report.files_scanned, 1)

    def test_normal_files_are_not_counted(self):
        d = make({".env.example": "", "app.py": "print('hi')\n"})
        self.assertEqual(scan(d).skipped_large, 0)

    def test_text_output_mentions_the_skipped_file(self):
        d = make({".env.example": "", "bundle.js": "X" * (scanner.MAX_FILE_BYTES + 1)})
        out = io.StringIO()
        with redirect_stdout(out):
            main(["check", str(d)])
        self.assertIn("1 file(s) too large to scan", out.getvalue())


if __name__ == "__main__":
    unittest.main()
