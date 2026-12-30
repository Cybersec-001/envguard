"""--json says whether the run failed, not only what it found."""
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


def run_json(args) -> tuple:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(args)
    return code, json.loads(out.getvalue())


class JsonStatusTests(unittest.TestCase):
    def test_clean_project_says_it_passed(self):
        d = make({"a.py": "os.getenv('A')\n", ".env.example": "A=\n"})
        code, body = run_json(["check", str(d), "--json"])
        self.assertEqual(code, 0)
        self.assertFalse(body["failed"])
        self.assertFalse(body["strict"])

    def test_warnings_only_pass_without_strict(self):
        d = make({"a.py": "x = 1\n", ".env.example": "UNUSED=\n"})
        code, body = run_json(["check", str(d), "--json"])
        self.assertEqual(code, 0)
        self.assertFalse(body["failed"])

        code, body = run_json(["check", str(d), "--json", "--strict"])
        self.assertEqual(code, 1)
        self.assertTrue(body["failed"])
        self.assertTrue(body["strict"])

    def test_an_error_fails_with_or_without_strict(self):
        d = make({"a.py": "os.getenv('MISSING_ONE')\n", ".env.example": ""})
        for extra in ([], ["--strict"]):
            code, body = run_json(["check", str(d), "--json", *extra])
            self.assertEqual(code, 1)
            self.assertTrue(body["failed"])


if __name__ == "__main__":
    unittest.main()
