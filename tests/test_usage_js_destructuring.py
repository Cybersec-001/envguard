"""process.env destructuring: `const { A, B } = process.env` reads both."""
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


def unused_vars(report):
    return {f.message.split(" ")[0] for f in report.findings if f.kind == "unused"}


class JsEnvDestructuringTests(unittest.TestCase):
    """Destructured reads must count, or a declared var looks unused."""

    def test_shorthand_names_are_detected(self):
        d = make({
            ".env.example": "API_URL=\nTOKEN=\n",
            "client.js": "const { API_URL, TOKEN } = process.env;\n",
        })
        report = scan(d)
        self.assertEqual(missing_vars(report), set())
        self.assertEqual(unused_vars(report), set())

    def test_renamed_and_defaulted_names_are_detected(self):
        d = make({
            ".env.example": "API_URL=\nPORT=\n",
            "config.ts": 'const { API_URL: url, PORT = "3000" } = process.env;\n',
        })
        report = scan(d)
        self.assertEqual(missing_vars(report), set())
        self.assertEqual(unused_vars(report), set())

    def test_undeclared_destructured_name_is_still_flagged(self):
        d = make({
            ".env.example": "",
            "client.js": "const { MISSING_VAR } = process.env;\n",
        })
        self.assertEqual(missing_vars(scan(d)), {"MISSING_VAR"})

    def test_rest_element_is_not_a_name(self):
        d = make({
            ".env.example": "",
            "client.mjs": "const { ...rest } = process.env;\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_import_meta_env_destructuring_is_detected(self):
        d = make({
            ".env.example": "VITE_API_URL=\n",
            "main.tsx": "const { VITE_API_URL } = import.meta.env;\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())


class SingleFileComponentTests(unittest.TestCase):
    """Vite/Astro components read env vars too; their files are code."""

    def test_vue_and_svelte_import_meta_env_counts(self):
        d = make({
            ".env.example": "VITE_API_URL=\nVITE_WS_URL=\n",
            "src/App.vue": '<script setup>\nconst api = import.meta.env.VITE_API_URL\n</script>\n',
            "src/Panel.svelte": '<script>\nconst ws = import.meta.env.VITE_WS_URL\n</script>\n',
        })
        report = scan(d)
        self.assertEqual(unused_vars(report), set())

    def test_astro_process_env_counts(self):
        d = make({
            ".env.example": "PUBLIC_SITE=\n",
            "src/pages/index.astro": '---\nconst site = process.env.PUBLIC_SITE\n---\n',
        })
        report = scan(d)
        self.assertEqual(unused_vars(report), set())


if __name__ == "__main__":
    unittest.main()
