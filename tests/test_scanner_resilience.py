import tempfile
import unittest
from pathlib import Path

from envguard import scanner
from envguard.scanner import scan, shannon_entropy


def make(files: dict) -> Path:
    d = Path(tempfile.mkdtemp())
    for name, content in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")
    return d


class ResilienceTests(unittest.TestCase):
    """Unreadable or oversized files must be skipped, not crash the scan."""

    def test_oversized_file_is_skipped(self):
        big = "X" * (scanner.MAX_FILE_BYTES + 1)
        d = make({".env.example": "", "big.py": big})
        report = scan(d)
        self.assertEqual(report.files_scanned, 1)  # only .env.example is counted
        self.assertEqual(report.findings, [])

    def test_undecodable_file_is_skipped(self):
        d = make({".env.example": "", "bad.py": b"\xff\xfe\x00\x01 invalid utf-8"})
        report = scan(d)
        self.assertEqual(report.files_scanned, 1)  # only .env.example is counted
        self.assertEqual(report.findings, [])

    def test_malformed_env_lines_are_skipped(self):
        d = make({".env": "NO_EQUALS_SIGN\n1BAD_KEY=x\n spaced key = y\nGOOD=1\n"})
        from envguard.scanner import parse_env_file
        self.assertEqual(parse_env_file(d / ".env"), {"GOOD": "1"})

    def test_entropy_of_empty_string(self):
        self.assertEqual(shannon_entropy(""), 0.0)

    def test_finding_to_dict(self):
        from envguard.scanner import Finding
        f = Finding("missing", "error", "X is used but not declared", "a.py", 3)
        self.assertEqual(f.to_dict(), {"kind": "missing", "severity": "error",
                                       "message": "X is used but not declared",
                                       "file": "a.py", "line": 3})


if __name__ == "__main__":
    unittest.main()
