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


class ComposeUsageTests(unittest.TestCase):
    """Variables read from compose files are used, not missing."""

    def test_compose_variable_counts_as_usage(self):
        d = make({".env.example": "REDIS_URL=\n",
                  "docker-compose.yml": "services:\n  api:\n    environment:\n"
                                        "      - REDIS_URL=${REDIS_URL}\n"})
        report = scan(d)
        self.assertIn("REDIS_URL", report.used_vars)
        self.assertEqual(report.findings, [])

    def test_compose_variable_undeclared_is_flagged(self):
        d = make({".env.example": "",
                  "compose.yaml": "services:\n  db:\n    image: postgres\n"
                                  "    environment:\n      PGPASSWORD: ${DB_PASSWORD}\n"})
        kinds = {(f.kind, f.message.split()[0]) for f in scan(d).findings}
        self.assertIn(("missing", "DB_PASSWORD"), kinds)

    def test_default_value_form_is_read(self):
        d = make({".env.example": "PORT=\n", "compose.yaml": 'ports:\n  - "${PORT:-8000}:8000"\n'})
        self.assertIn("PORT", scan(d).used_vars)

    def test_workflow_expressions_are_not_env_vars(self):
        d = make({".env.example": "",
                  ".github/workflows/ci.yml": "steps:\n  - run: echo ${{ matrix.python }}\n"})
        self.assertEqual(scan(d).used_vars, {})

    def test_yaml_variable_missing_from_example_is_reported_once(self):
        d = make({".env.example": "",
                  "deploy.yml": "url: ${API_BASE}\npath: ${API_BASE}/v1\n"})
        findings = [f for f in scan(d).findings if f.kind == "missing"]
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].line, 1)


if __name__ == "__main__":
    unittest.main()
