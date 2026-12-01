import tempfile
import unittest
from pathlib import Path

from envguard.scanner import scan


def make(files: dict) -> Path:
    d = Path(tempfile.mkdtemp())
    for name, content in files.items.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return d


def missing_vars(report):
    return {f.message.split(" ")[0] for f in report.findings if f.kind == "missing"}


class PythonFromImportUsageTests(unittest.TestCase):
    """Usage written as `from os import environ` (or setdefault) must count."""

    def test_environ_get_from_import_is_detected(self):
        d = make({
            ".env.example": "DB_URL=\n",
            "app.py": "from os import environ\nurl = environ.get('DB_URL')\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_environ_subscript_from_import_is_detected(self):
        d = make({
            ".env.example": "DB_URL=\n",
            "app.py": "from os import environ\nurl = environ['DB_URL']\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_environ_setdefault_is_detected(self):
        d = make({
            ".env.example": "DB_URL=\n",
            "app.py": "import os\nos.environ.setdefault('DB_URL', 'sqlite:///x.db')\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_undeclared_from_import_var_still_flagged(self):
        d = make({
            ".env.example": "",
            "app.py": "from os import environ\nurl = environ.get('MISSING_VAR')\n",
        })
        self.assertEqual(missing_vars(scan(d)), {"MISSING_VAR"})


if __name__ == "__main__":
    unittest.main()
