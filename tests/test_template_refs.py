"""A template value that references another key counts as reading that key."""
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


def unused(report):
    return {f.message.split()[0] for f in report.findings if f.kind == "unused"}


class TemplateReferenceTests(unittest.TestCase):
    def test_key_referenced_from_another_value_is_not_unused(self):
        d = make({
            "app.py": "os.getenv('DATABASE_URL')\n",
            ".env.example": "DB_HOST=localhost\nDATABASE_URL=postgres://${DB_HOST}/app\n",
        })
        self.assertEqual(unused(scan(d)), set())

    def test_key_nobody_reads_is_still_reported(self):
        d = make({
            "app.py": "os.getenv('DATABASE_URL')\n",
            ".env.example": "DB_HOST=localhost\nDB_PORT=5432\n"
                            "DATABASE_URL=postgres://${DB_HOST}/app\n",
        })
        self.assertEqual(unused(scan(d)), {"DB_PORT"})

    def test_plain_values_are_untouched(self):
        d = make({
            "app.py": "os.getenv('A')\n",
            ".env.example": "A=1\nB=2\n",
        })
        self.assertEqual(unused(scan(d)), {"B"})


if __name__ == "__main__":
    unittest.main()
