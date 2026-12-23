"""A later !pattern re-includes a file, the way git reads .gitignore."""
import tempfile
import unittest
from pathlib import Path

from envguard.scanner import is_ignored, load_gitignore, scan


def make(files: dict) -> Path:
    d = Path(tempfile.mkdtemp())
    for name, content in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return d


class GitignoreNegationTests(unittest.TestCase):
    def test_a_negation_re_includes_the_file(self):
        d = make({".gitignore": "*.local\n!.env.local\n"})
        patterns = load_gitignore(d)
        self.assertFalse(is_ignored(".env.local", patterns))
        self.assertTrue(is_ignored("other.local", patterns))

    def test_the_last_match_wins(self):
        patterns = [("*.local", False), ("!.env.local", True), ("*.local", False)]
        self.assertTrue(is_ignored(".env.local", patterns))

    def test_an_env_file_re_included_by_gitignore_is_reported(self):
        # .env* is ignored, then .env.local is allowed back in: envguard must say so
        d = make({".gitignore": ".env*\n!.env.local\n", ".env.local": "TOKEN=abc\n"})
        messages = [f.message for f in scan(d).findings if f.kind == "gitignore"]
        self.assertEqual(len(messages), 1)
        self.assertIn(".env.local", messages[0])

    def test_a_plain_ignored_env_file_stays_quiet(self):
        d = make({".gitignore": ".env*\n", ".env.local": "TOKEN=abc\n"})
        self.assertEqual([f for f in scan(d).findings if f.kind == "gitignore"], [])
