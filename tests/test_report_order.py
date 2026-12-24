"""The same tree must produce the same report, in the same order, every time."""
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


class ReportOrderTests(unittest.TestCase):
    def test_findings_come_out_in_path_order(self):
        d = make({
            ".env.example": "ONE=1\nTWO=2\nTHREE=3\n",
            "zeta.py": 'import os\nos.getenv("MISSING_Z")\n',
            "alpha.py": 'import os\nos.getenv("MISSING_A")\n',
            "beta/nested.py": 'import os\nos.getenv("MISSING_B")\n',
        })
        files = [f.file for f in scan(d).findings if f.kind == "missing"]
        self.assertEqual(files, sorted(files))

    def test_two_runs_agree(self):
        d = make({".env.example": "ONE=1\n", "a.py": 'import os\nos.getenv("NOPE")\n',
                  "b/c.py": 'import os\nos.getenv("ALSO_NOPE")\n'})
        first = [(f.kind, f.file, f.line) for f in scan(d).findings]
        second = [(f.kind, f.file, f.line) for f in scan(d).findings]
        self.assertEqual(first, second)

    def test_findings_about_different_files_come_out_in_path_order(self):
        # The walk hands files back in directory order, which differs between
        # filesystems, so findings about separate files must be sorted by path.
        d = make({".env.example": "X=1\n",
                  "zebra.py": 'KEY = "AKIAABCDEFGHIJKLMNOP"\n',
                  "alpha.py": 'KEY = "AKIAABCDEFGHIJKLMNOP"\n',
                  "mango.py": 'KEY = "AKIAABCDEFGHIJKLMNOP"\n'})
        files = [f.file for f in scan(d).findings if f.kind == "secret"]
        self.assertEqual(files, ["alpha.py", "mango.py", "zebra.py"])
