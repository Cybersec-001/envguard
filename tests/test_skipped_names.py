"""--json names the files it could not scan, not only how many."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from envguard.cli import main
from envguard.scanner import MAX_FILE_BYTES


def run_json(args) -> dict:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        main(args)
    return json.loads(out.getvalue())


class SkippedFileNamesTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "app.py").write_text("os.getenv('A')\n", encoding="utf-8")
        (self.root / ".env.example").write_text("A=\n", encoding="utf-8")

    def test_a_file_too_large_to_scan_is_named(self):
        (self.root / "huge.py").write_text("#" * (MAX_FILE_BYTES + 1), encoding="utf-8")
        body = run_json(["check", str(self.root), "--json"])
        self.assertEqual(body["skipped_large"], 1)
        self.assertEqual(body["skipped_large_files"], ["huge.py"])

    def test_a_file_that_cannot_be_read_is_named(self):
        (self.root / "binary.py").write_bytes(b"\xff\xfe\x00bad")
        body = run_json(["check", str(self.root), "--json"])
        self.assertEqual(body["skipped_unreadable"], 1)
        self.assertEqual(body["skipped_unreadable_files"], ["binary.py"])

    def test_a_clean_scan_has_empty_lists(self):
        body = run_json(["check", str(self.root), "--json"])
        self.assertEqual(body["skipped_large_files"], [])
        self.assertEqual(body["skipped_unreadable_files"], [])


if __name__ == "__main__":
    unittest.main()
