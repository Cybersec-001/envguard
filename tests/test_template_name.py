"""The summary says which template file was read when it is not the usual one."""
import contextlib
import io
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
        main(argv)
    return out.getvalue()


class TemplateNameTests(unittest.TestCase):
    def test_the_fallback_template_is_named(self):
        d = make({".env.sample": "PORT=1\n", "app.py": 'import os\nos.getenv("PORT")\n'})
        out = run(["check", str(d)])
        self.assertIn("(read .env.sample)", out)

    def test_the_usual_name_is_not_repeated(self):
        d = make({".env.example": "PORT=1\n", "app.py": 'import os\nos.getenv("PORT")\n'})
        out = run(["check", str(d)])
        self.assertNotIn("(read", out)

    def test_an_explicit_example_is_not_repeated_either(self):
        d = make({"env.tmpl": "PORT=1\n", "app.py": 'import os\nos.getenv("PORT")\n'})
        out = run(["check", str(d), "--example", "env.tmpl"])
        self.assertNotIn("(read", out)
