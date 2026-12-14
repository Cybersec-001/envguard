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


class ShellQuoteTests(unittest.TestCase):
    def test_hash_inside_double_quotes_is_not_a_comment(self):
        d = make({"run.sh": 'echo "total # ${TOTAL_COST}"\n', ".env.example": ""})
        self.assertIn("TOTAL_COST", scan(d).used_vars)

    def test_hash_comment_is_still_ignored(self):
        d = make({"run.sh": "echo hi  # $COMMENTED_OUT\n", ".env.example": ""})
        self.assertEqual(scan(d).used_vars, {})

    def test_single_quoted_names_are_still_literal(self):
        d = make({"run.sh": "echo '$LITERAL_NAME'\n", ".env.example": ""})
        self.assertEqual(scan(d).used_vars, {})

    def test_hash_inside_a_word_is_not_a_comment(self):
        d = make({"run.sh": "echo prefix#${AFTER_HASH}\n", ".env.example": ""})
        self.assertIn("AFTER_HASH", scan(d).used_vars)


if __name__ == "__main__":
    unittest.main()
