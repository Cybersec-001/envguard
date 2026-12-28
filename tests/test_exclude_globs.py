"""--exclude globs cover the paths people actually write."""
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


def used(report):
    return set(report.used_vars)


class ExcludeGlobTests(unittest.TestCase):
    def setUp(self):
        self.root = make({
            "app.py": "os.getenv('APP_VAR')\n",
            "tests/test_app.py": "os.getenv('TEST_VAR')\n",
            ".env.example": "APP_VAR=\nTEST_VAR=\n",
        })

    def test_double_star_prefix_reaches_the_top_level_folder(self):
        report = scan(self.root, exclude=["**/tests/*"])
        self.assertEqual(used(report), {"APP_VAR"})

    def test_plain_relative_glob_still_works(self):
        report = scan(self.root, exclude=["tests/*"])
        self.assertEqual(used(report), {"APP_VAR"})

    def test_suffix_glob_still_works(self):
        report = scan(self.root, exclude=["*_app.py"])
        self.assertEqual(used(report), {"APP_VAR"})

    def test_pattern_matching_nothing_excludes_nothing(self):
        report = scan(self.root, exclude=["**/nothing/*"])
        self.assertEqual(used(report), {"APP_VAR", "TEST_VAR"})


if __name__ == "__main__":
    unittest.main()
