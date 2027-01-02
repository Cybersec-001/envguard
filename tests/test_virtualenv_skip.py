"""A virtualenv is skipped however its folder is named."""
import tempfile
import unittest
from pathlib import Path

from envguard.scanner import scan


class VirtualenvSkipTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "app.py").write_text("import os\nos.getenv('APP_KEY')\n", encoding="utf-8")
        (self.root / ".env.example").write_text("APP_KEY=\n", encoding="utf-8")

    def make_venv(self, name, marker):
        lib = self.root / name / "lib" / "python3.11" / "site-packages"
        lib.mkdir(parents=True)
        (lib / "third_party.py").write_text("import os\nos.getenv('LIBRARY_SETTING')\n", encoding="utf-8")
        if marker == "cfg":
            (self.root / name / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
        else:
            bin_dir = self.root / name / ("Scripts" if marker == "windows" else "bin")
            bin_dir.mkdir(parents=True, exist_ok=True)
            (bin_dir / "activate").write_text("# activate\n", encoding="utf-8")

    def assert_skipped(self, name):
        report = scan(self.root)
        self.assertNotIn("LIBRARY_SETTING", report.used_vars)
        self.assertEqual(report.files_scanned, 2)  # app.py and .env.example
        self.assertNotIn("missing", [f.kind for f in report.findings])

    def test_an_unusually_named_virtualenv_is_skipped(self):
        self.make_venv("env", "cfg")
        self.assert_skipped("env")

    def test_a_posix_virtualenv_without_pyvenv_cfg_is_skipped(self):
        self.make_venv("myenv", "posix")
        self.assert_skipped("myenv")

    def test_a_windows_virtualenv_is_skipped(self):
        self.make_venv("winenv", "windows")
        self.assert_skipped("winenv")

    def test_a_plain_folder_that_is_not_a_virtualenv_is_still_scanned(self):
        lib = self.root / "env" / "src"
        lib.mkdir(parents=True)
        (lib / "ours.py").write_text("import os\nos.getenv('OUR_SETTING')\n", encoding="utf-8")
        report = scan(self.root)
        self.assertIn("OUR_SETTING", report.used_vars)
