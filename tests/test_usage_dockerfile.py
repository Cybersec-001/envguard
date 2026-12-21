"""A variable read only inside a Dockerfile is still used, not unused."""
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
    return [f.message for f in report.findings if f.kind == "unused"]


class DockerfileUsageTests(unittest.TestCase):
    def test_variable_used_in_a_dockerfile_is_not_unused(self):
        d = make({
            ".env.example": "DATABASE_URL=postgres://localhost/app\n",
            "Dockerfile": "FROM python:3.12\nENV APP_DB=${DATABASE_URL}\n",
        })
        self.assertEqual(unused(scan(d)), [])

    def test_alternate_dockerfile_names_are_read(self):
        d = make({
            ".env.example": "REDIS_URL=redis://cache:6379\n",
            "Dockerfile.dev": "FROM python:3.12\nCMD [\"python\", \"-m\", \"app\"]\nENV CACHE=$REDIS_URL\n",
            "deploy/app.dockerfile": "FROM alpine\nRUN echo ${REDIS_URL}\n",
        })
        self.assertEqual(unused(scan(d)), [])

    def test_a_dockerfile_reference_without_a_declaration_is_reported(self):
        d = make({
            ".env.example": "OTHER=1\n",
            "Dockerfile": "FROM python:3.12\nENV MISSING_ONE=${NOT_DECLARED}\n",
        })
        messages = [f.message for f in scan(d).findings if f.kind == "missing"]
        self.assertEqual(len(messages), 1)
        self.assertIn("NOT_DECLARED", messages[0])
