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


class ShellUsageTests(unittest.TestCase):
    """$VAR and ${VAR} expansions in .sh files must count as usage."""

    def test_braced_expansion_is_detected(self):
        d = make({
            ".env.example": "DB_URL=\n",
            "deploy.sh": "#!/bin/sh\necho \"${DB_URL}\"\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_plain_expansion_is_detected(self):
        d = make({
            ".env.example": "API_KEY=\n",
            "deploy.sh": "#!/bin/sh\ncurl -H \"Authorization: Bearer $API_KEY\" https://x\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_expansions_with_operators_are_detected(self):
        d = make({
            ".env.example": "API_URL=\nTOKEN=\n",
            "deploy.sh": "#!/bin/sh\necho \"${API_URL:-http://localhost}\"\n: \"${TOKEN:=fallback}\"\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_expansion_with_stripped_operator_still_flags_undeclared(self):
        d = make({
            ".env.example": "",
            "deploy.sh": "#!/bin/sh\necho \"${MISSING_VAR:?required}\"\n",
        })
        self.assertEqual(missing_vars(scan(d)), {"MISSING_VAR"})

    def test_undeclared_shell_var_still_flagged(self):
        d = make({
            ".env.example": "",
            "deploy.sh": "#!/bin/sh\necho \"$MISSING_VAR\"\n",
        })
        self.assertEqual(missing_vars(scan(d)), {"MISSING_VAR"})

    def test_positional_and_builtin_vars_ignored(self):
        d = make({
            ".env.example": "",
            "deploy.sh": "#!/bin/sh\necho \"$1 $PATH $HOME\"\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_printenv_is_detected(self):
        d = make({
            ".env.example": "REGION=\n",
            "deploy.sh": "#!/bin/sh\nprintenv REGION\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_printenv_undeclared_still_flagged(self):
        d = make({
            ".env.example": "",
            "deploy.sh": "#!/bin/sh\nprintenv MISSING_REGION\n",
        })
        self.assertEqual(missing_vars(scan(d)), {"MISSING_REGION"})

    def test_single_quoted_text_is_not_a_usage(self):
        # The shell never expands $VAR inside single quotes.
        d = make({
            ".env.example": "",
            "deploy.sh": "#!/bin/sh\necho 'no expansion here: $MISSING_VAR'\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_comment_text_is_not_a_usage(self):
        d = make({
            ".env.example": "",
            "deploy.sh": "#!/bin/sh\n# TODO read $MISSING_VAR once the API lands\ntrue\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_double_quoted_expansion_next_to_single_quotes_is_detected(self):
        d = make({
            ".env.example": "REGION=\n",
            "deploy.sh": "#!/bin/sh\necho 'region:' \"$REGION\"\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_loop_variable_is_not_a_usage(self):
        # `for f in *.log` defines f in the script; it is not an env var.
        d = make({
            ".env.example": "",
            "rotate.sh": "#!/bin/sh\nfor f in *.log; do gzip \"$f\"; done\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_variable_the_script_assigns_is_not_a_usage(self):
        d = make({
            ".env.example": "",
            "build.sh": "#!/bin/sh\nout=build/app.tar\ntar -cf \"$out\" app\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())

    def test_env_read_after_assignment_of_other_vars_still_flagged(self):
        d = make({
            ".env.example": "",
            "deploy.sh": "#!/bin/sh\nfor host in a b; do ssh \"$host\" \"$DEPLOY_TOKEN\"; done\n",
        })
        self.assertEqual(missing_vars(scan(d)), {"DEPLOY_TOKEN"})

    def test_shell_patterns_not_applied_to_other_languages(self):
        # $name in PHP is an ordinary variable, not an env lookup.
        d = make({
            ".env.example": "",
            "index.php": "<?php\n$name = 'x';\n?>\n",
        })
        self.assertEqual(missing_vars(scan(d)), set())


if __name__ == "__main__":
    unittest.main()
