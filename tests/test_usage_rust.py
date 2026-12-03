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


def missing_vars(report):
    return {f.message.split(" ")[0] for f in report.findings if f.kind == "missing"}


class RustUsageTests(unittest.TestCase):
    """std::env::var("X") reads in Rust must count as usage."""

    def test_env_var_is_detected(self):
        d = make({
            ".env.example": "DATABASE_URL=\n",
            "main.rs": 'fn main() {\n    let url = std::env::var("DATABASE_URL").unwrap();\n}\n',
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_env_macro_is_detected(self):
        d = make({
            ".env.example": "STATIC_URL=\n",
            "main.rs": 'fn main() {\n    let url = env!("STATIC_URL");\n}\n',
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_option_env_macro_undeclared_still_flagged(self):
        d = make({
            ".env.example": "",
            "main.rs": 'fn main() {\n    let url = option_env!("RUST_MISSING");\n}\n',
        })
        self.assertEqual(missing_vars(scan(d)), {"RUST_MISSING"})

    def test_undeclared_rust_var_still_flagged(self):
        d = make({
            ".env.example": "",
            "main.rs": 'fn main() {\n    let url = std::env::var("MISSING_VAR").unwrap();\n}\n',
        })
        self.assertEqual(missing_vars(scan(d)), {"MISSING_VAR"})


if __name__ == "__main__":
    unittest.main()
