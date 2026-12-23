"""A file envguard cannot read is counted, not silently ignored."""
import contextlib
import io
import json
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
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")
    return d


class UnreadableFileTests(unittest.TestCase):
    def test_a_binary_file_is_counted(self):
        d = make({".env.example": "PORT=1\n", "app.py": b"\xff\xfe\x00binary", "ok.py": "print(1)\n"})
        report = scan(d)
        self.assertEqual(report.skipped_unreadable, 1)
        self.assertEqual(report.files_scanned, 2)  # .env.example and ok.py

    def test_the_text_summary_mentions_it(self):
        d = make({".env.example": "PORT=1\n", "app.py": b"\xff\xfe\x00binary"})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["check", str(d)])
        self.assertIn("could not be read", out.getvalue())

    def test_the_json_summary_carries_the_count(self):
        d = make({".env.example": "PORT=1\n", "app.py": b"\xff\xfe\x00binary"})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["check", str(d), "--json"])
        self.assertEqual(json.loads(out.getvalue())["skipped_unreadable"], 1)
