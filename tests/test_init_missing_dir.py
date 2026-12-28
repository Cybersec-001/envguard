"""envguard init: a template path inside a folder that does not exist yet."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from envguard.cli import main


class InitMissingDirTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "app.py").write_text("os.getenv('API_KEY')\n", encoding="utf-8")

    def test_reports_the_path_instead_of_raising(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = main(["init", str(self.root), "--example", "config/.env.example"])
        self.assertEqual(code, 2)
        self.assertIn("could not write", err.getvalue())
        self.assertIn("config/.env.example", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())
        self.assertFalse((self.root / "config" / ".env.example").exists())

    def test_writes_when_the_folder_exists(self):
        (self.root / "config").mkdir()
        with contextlib.redirect_stdout(io.StringIO()):
            code = main(["init", str(self.root), "--example", "config/.env.example"])
        self.assertEqual(code, 0)
        self.assertIn("API_KEY=", (self.root / "config" / ".env.example").read_text())


if __name__ == "__main__":
    unittest.main()
