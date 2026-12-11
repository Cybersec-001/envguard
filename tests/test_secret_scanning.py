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


class SecretScanningTests(unittest.TestCase):
    def test_file_named_envguard_py_is_scanned(self):
        # A project file that happens to be called envguard.py is not special.
        d = make({".env.example": "", "envguard.py": 'AWS_KEY = "AKIAIOSFODNN7EXAMPLE"\n'})
        secrets = [f for f in scan(d).findings if f.kind == "secret"]
        self.assertEqual(len(secrets), 1)
        self.assertIn("AWS access key", secrets[0].message)

    def test_template_values_are_not_reported(self):
        d = make({".env.example": "AWS_KEY=AKIAIOSFODNN7EXAMPLE\n"})
        self.assertEqual([f for f in scan(d).findings if f.kind == "secret"], [])


if __name__ == "__main__":
    unittest.main()
