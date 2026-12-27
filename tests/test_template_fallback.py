"""A project that names its template .env.sample or .env.template still works."""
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


class TemplateFallbackTests(unittest.TestCase):
    def test_env_sample_is_read_when_the_example_is_absent(self):
        d = make({".env.sample": "DATABASE_URL=postgres://localhost/app\n",
                  "app.py": 'import os\nos.getenv("DATABASE_URL")\n'})
        kinds = [f.kind for f in scan(d).findings]
        self.assertNotIn("missing", kinds)
        self.assertNotIn("unused", kinds)

    def test_env_template_is_read_when_the_example_is_absent(self):
        d = make({".env.template": "PORT=8000\n",
                  "app.py": 'import os\nos.getenv("PORT")\n'})
        self.assertEqual([f.kind for f in scan(d).findings], [])

    def test_a_missing_template_still_warns(self):
        d = make({"app.py": 'import os\nos.getenv("PORT")\n'})
        messages = [f.message for f in scan(d).findings
                    if f.kind == "missing" and "not found" in f.message]
        self.assertEqual(len(messages), 1)
        self.assertIn(".env.example not found", messages[0])

    def test_the_named_example_still_wins(self):
        d = make({".env.example": "ONE=1\n", ".env.sample": "TWO=2\n",
                  "app.py": 'import os\nos.getenv("ONE")\n'})
        self.assertEqual([f.kind for f in scan(d).findings], [])


class EnvDistTemplateTests(unittest.TestCase):
    """A .env.dist file is a committed template, the same as .env.example."""

    def test_a_dist_file_declares_the_variables(self):
        d = make({".env.dist": "DB_HOST=localhost\n",
                  "app.py": 'import os\nos.getenv("DB_HOST")\n'})
        report = scan(d)
        self.assertEqual([f for f in report.findings if f.kind == "missing"], [])
        self.assertEqual(report.template, ".env.dist")

    def test_a_dist_file_is_not_treated_as_a_real_env_file(self):
        # .env.dist is meant to be committed, so asking for it to be ignored
        # would be wrong.
        d = make({".gitignore": ".env\n", ".env.dist": "TOKEN=change-me\n"})
        self.assertNotIn("gitignore", [f.kind for f in scan(d).findings])


class ByteOrderMarkTests(unittest.TestCase):
    def test_a_template_saved_with_a_bom_still_declares_its_first_key(self):
        # Notepad and friends add a byte-order mark; without utf-8-sig the
        # first key hides behind it and is reported as undeclared.
        d = make({})
        (d / ".env.example").write_bytes("\ufeffDB_HOST=localhost\nAPI_URL=http://x\n".encode("utf-8"))
        (d / "app.py").write_text('import os\nos.getenv("DB_HOST")\nos.getenv("API_URL")\n', encoding="utf-8")
        report = scan(d)
        self.assertEqual([f for f in report.findings if f.kind == "missing"], [])
        self.assertEqual(sorted(report.declared_vars), ["API_URL", "DB_HOST"])
