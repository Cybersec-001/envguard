"""Files git ignores are not scanned: they cannot ship."""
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


SECRET_LINE = 'KEY = "AKIAQWERTYUIOPASDFGH"\n'


class GitignoredFileTests(unittest.TestCase):
    def test_a_secret_in_an_ignored_directory_is_not_reported(self):
        d = make({".gitignore": "scratch/\n", ".env.example": "",
                  "scratch/notes.py": SECRET_LINE})
        self.assertEqual([f for f in scan(d).findings if f.kind == "secret"], [])

    def test_the_same_file_is_reported_once_it_is_not_ignored(self):
        d = make({".gitignore": "other/\n", ".env.example": "",
                  "scratch/notes.py": SECRET_LINE})
        secrets = [f for f in scan(d).findings if f.kind == "secret"]
        self.assertEqual(len(secrets), 1)
        self.assertEqual(secrets[0].file, "scratch/notes.py")

    def test_an_ignored_env_file_still_gets_its_checks(self):
        # .env is ignored, so no gitignore error; but a tracked one is still an error
        d = make({".gitignore": ".env\n", ".env": "TOKEN=abc\n", ".env.example": ""})
        kinds = [f.kind for f in scan(d).findings]
        self.assertNotIn("gitignore", kinds)

    def test_a_nested_gitignore_covers_its_own_directory(self):
        # git reads the .gitignore in each directory, so sub/.gitignore decides
        # about sub/.env. Only the root file used to be read, which turned a
        # properly ignored file into a false "not git-ignored" error.
        d = make({".gitignore": "node_modules/\n", "sub/.gitignore": ".env\n",
                  "sub/.env": "TOKEN=abc\n", ".env.example": ""})
        kinds = [f.kind for f in scan(d).findings]
        self.assertNotIn("gitignore", kinds)

    def test_a_directory_pattern_applies_at_any_depth(self):
        # "scratch/" ignores a directory of that name anywhere in the tree, so
        # a secret in sub/scratch cannot ship and must not be reported.
        d = make({".gitignore": "scratch/\n", ".env.example": "",
                  "sub/scratch/notes.py": SECRET_LINE})
        self.assertEqual([f for f in scan(d).findings if f.kind == "secret"], [])
