import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from envguard.cli import main
from envguard.scanner import parse_env_file, scan, shannon_entropy

ROOT = Path(__file__).resolve().parent.parent


def make(files: dict) -> Path:
    d = Path(tempfile.mkdtemp())
    for name, content in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return d


class ParseTests(unittest.TestCase):
    def test_parse_env(self):
        d = make({".env": "# c\nA=1\nexport B='two'\n\nbad line\nC=\n"})
        self.assertEqual(parse_env_file(d / ".env"), {"A": "1", "B": "two", "C": ""})

    def test_entropy(self):
        self.assertLess(shannon_entropy("aaaaaaaa"), 1)
        self.assertGreater(shannon_entropy("aZ3$kP9qLm2Xv7Rt"), 3)


class DriftTests(unittest.TestCase):
    def test_missing_and_unused(self):
        d = make({"app.py": "import os\nos.getenv('DB_URL')\nos.environ['API_HOST']\n",
                  ".env.example": "DB_URL=\nOLD_VAR=\n"})
        r = scan(d)
        kinds = {(f.kind, f.message.split()[0]) for f in r.findings}
        self.assertIn(("missing", "API_HOST"), kinds)
        self.assertIn(("unused", "OLD_VAR"), kinds)
        self.assertNotIn(("missing", "DB_URL"), kinds)

    def test_node_and_vite_and_go(self):
        d = make({"a.js": "const k = process.env.STRIPE_ID; const v = import.meta.env.VITE_X;",
                  "m.go": 'x := os.Getenv("GO_VAR")', ".env.example": ""})
        r = scan(d)
        self.assertEqual(set(r.used_vars), {"STRIPE_ID", "VITE_X", "GO_VAR"})

    def test_go_lookupenv_is_detected(self):
        d = make({"m.go": 'x, ok := os.LookupEnv("GO_LOOKUP")', ".env.example": "GO_LOOKUP=\n"})
        r = scan(d)
        self.assertIn("GO_LOOKUP", r.used_vars)
        self.assertNotIn(("missing", "GO_LOOKUP"), {(f.kind, f.message.split()[0]) for f in r.findings})

    def test_go_lookupenv_undeclared_still_flagged(self):
        d = make({"m.go": 'x, _ := os.LookupEnv("GO_MISSING")', ".env.example": ""})
        kinds = {(f.kind, f.message.split()[0]) for f in scan(d).findings}
        self.assertIn(("missing", "GO_MISSING"), kinds)

    def test_ruby_env_fetch_is_detected(self):
        d = make({"app.rb": 'x = ENV.fetch("RUBY_VAR")', ".env.example": "RUBY_VAR=\n"})
        r = scan(d)
        self.assertIn("RUBY_VAR", r.used_vars)
        self.assertNotIn(("missing", "RUBY_VAR"), {(f.kind, f.message.split()[0]) for f in r.findings})

    def test_ruby_env_fetch_undeclared_still_flagged(self):
        d = make({"app.rb": 'x = ENV.fetch("RUBY_MISSING")', ".env.example": ""})
        kinds = {(f.kind, f.message.split()[0]) for f in scan(d).findings}
        self.assertIn(("missing", "RUBY_MISSING"), kinds)

    def test_deno_env_get_is_detected(self):
        d = make({"main.ts": 'const x = Deno.env.get("DENO_VAR");', ".env.example": "DENO_VAR=\n"})
        r = scan(d)
        self.assertIn("DENO_VAR", r.used_vars)
        self.assertNotIn(("missing", "DENO_VAR"), {(f.kind, f.message.split()[0]) for f in r.findings})

    def test_deno_env_get_undeclared_still_flagged(self):
        d = make({"main.ts": 'const x = Deno.env.get("DENO_MISSING");', ".env.example": ""})
        kinds = {(f.kind, f.message.split()[0]) for f in scan(d).findings}
        self.assertIn(("missing", "DENO_MISSING"), kinds)

    def test_c_getenv_is_detected(self):
        d = make({"main.c": '#include <stdlib.h>\nint main() { return getenv("C_VAR") != 0; }\n',
                  ".env.example": "C_VAR=\n"})
        r = scan(d)
        self.assertIn("C_VAR", r.used_vars)
        self.assertNotIn(("missing", "C_VAR"), {(f.kind, f.message.split()[0]) for f in r.findings})

    def test_cpp_getenv_undeclared_still_flagged(self):
        d = make({"util.cpp": '#include <cstdlib>\nauto x = std::getenv("CPP_MISSING");\n',
                  ".env.example": ""})
        kinds = {(f.kind, f.message.split()[0]) for f in scan(d).findings}
        self.assertIn(("missing", "CPP_MISSING"), kinds)

    def test_environ_pop_is_detected(self):
        d = make({"a.py": 'os.environ.pop("POP_VAR", None)', ".env.example": "POP_VAR=\n"})
        r = scan(d)
        self.assertIn("POP_VAR", r.used_vars)
        self.assertNotIn(("missing", "POP_VAR"), {(f.kind, f.message.split()[0]) for f in r.findings})

    def test_environ_pop_undeclared_still_flagged(self):
        d = make({"a.py": 'os.environ.pop("POP_VAR_MISSING", None)', ".env.example": ""})
        kinds = {(f.kind, f.message.split()[0]) for f in scan(d).findings}
        self.assertIn(("missing", "POP_VAR_MISSING"), kinds)

    def test_node_optional_chaining_is_detected(self):
        d = make({"a.js": 'const x = process.env?.OPT_VAR;', ".env.example": "OPT_VAR=\n"})
        r = scan(d)
        self.assertIn("OPT_VAR", r.used_vars)
        self.assertNotIn(("missing", "OPT_VAR"), {(f.kind, f.message.split()[0]) for f in r.findings})

    def test_node_optional_chaining_undeclared_still_flagged(self):
        d = make({"a.js": 'const x = process.env?.OPT_VAR_MISSING;', ".env.example": ""})
        kinds = {(f.kind, f.message.split()[0]) for f in scan(d).findings}
        self.assertIn(("missing", "OPT_VAR_MISSING"), kinds)

    def test_csharp_env_is_detected(self):
        d = make({"a.cs": 'var x = Environment.GetEnvironmentVariable("CS_VAR");', ".env.example": "CS_VAR=\n"})
        r = scan(d)
        self.assertIn("CS_VAR", r.used_vars)
        self.assertNotIn(("missing", "CS_VAR"), {(f.kind, f.message.split()[0]) for f in r.findings})

    def test_csharp_env_undeclared_still_flagged(self):
        d = make({"a.cs": 'var x = Environment.GetEnvironmentVariable("CS_VAR_MISSING");', ".env.example": ""})
        kinds = {(f.kind, f.message.split()[0]) for f in scan(d).findings}
        self.assertIn(("missing", "CS_VAR_MISSING"), kinds)

    def test_elixir_env_is_detected(self):
        d = make({"a.ex": 'x = System.get_env("EX_VAR")', ".env.example": "EX_VAR=\n"})
        r = scan(d)
        self.assertIn("EX_VAR", r.used_vars)
        self.assertNotIn(("missing", "EX_VAR"), {(f.kind, f.message.split()[0]) for f in r.findings})

    def test_elixir_env_undeclared_still_flagged(self):
        d = make({"a.ex": 'x = System.get_env("EX_VAR_MISSING")', ".env.example": ""})
        kinds = {(f.kind, f.message.split()[0]) for f in scan(d).findings}
        self.assertIn(("missing", "EX_VAR_MISSING"), kinds)

    def test_swift_environment_is_detected(self):
        d = make({"a.swift": 'let x = ProcessInfo.processInfo.environment["SW_VAR"]', ".env.example": "SW_VAR=\n"})
        r = scan(d)
        self.assertIn("SW_VAR", r.used_vars)
        self.assertNotIn(("missing", "SW_VAR"), {(f.kind, f.message.split()[0]) for f in r.findings})

    def test_swift_environment_undeclared_still_flagged(self):
        d = make({"a.swift": 'let x = ProcessInfo.processInfo.environment["SW_VAR_MISSING"]', ".env.example": ""})
        kinds = {(f.kind, f.message.split()[0]) for f in scan(d).findings}
        self.assertIn(("missing", "SW_VAR_MISSING"), kinds)

    def test_builtins_and_ignore(self):
        d = make({"a.py": "os.getenv('PATH'); os.getenv('MINE')", ".env.example": ""})
        self.assertEqual(set(scan(d, ignore_vars=["MINE"]).used_vars), set())

    def test_skips_node_modules(self):
        d = make({"node_modules/x/i.js": "process.env.HIDDEN", "a.js": "1"})
        self.assertNotIn("HIDDEN", scan(d).used_vars)


class GitignoreTests(unittest.TestCase):
    def test_unignored_env_flagged(self):
        d = make({".env": "A=1\n", ".gitignore": "node_modules\n"})
        self.assertTrue(any(f.kind == "gitignore" for f in scan(d).findings))

    def test_ignored_env_ok(self):
        d = make({".env": "A=1\n", ".gitignore": ".env\n"})
        self.assertFalse(any(f.kind == "gitignore" for f in scan(d).findings))

    def test_example_never_flagged(self):
        d = make({".env.example": "A=\n", ".gitignore": "x\n"})
        self.assertFalse(any(f.kind == "gitignore" for f in scan(d).findings))


class SecretTests(unittest.TestCase):
    def test_known_formats(self):
        d = make({"c.py": "k = 'AKIAIOSFODNN7EXAMPLE'\n"
                          "t = 'ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8" + "'\n"})
        msgs = [f.message for f in scan(d).findings if f.kind == "secret"]
        self.assertEqual(len(msgs), 2)

    def test_assignment_high_entropy(self):
        d = make({"s.py": 'API_KEY = "x9Kq2LmZ8vTr4WpB7nYc"\n'})
        self.assertTrue(any(f.kind == "secret" for f in scan(d).findings))

    def test_placeholders_ignored(self):
        d = make({"s.py": 'password = "your-password-here"\ntoken = "changeme-example-token"\n'
                          'secret = os.environ["X_SECRET_VALUE_LONG"]\n'})
        self.assertFalse(any(f.kind == "secret" for f in scan(d).findings))

    def test_no_secrets_flag(self):
        d = make({"c.py": "k = 'AKIAIOSFODNN7EXAMPLE'"})
        self.assertFalse(any(f.kind == "secret" for f in scan(d, check_secrets=False).findings))


class ExcludeTests(unittest.TestCase):
    def test_exclude(self):
        d = make({"tests/t.py": "os.getenv('FIXTURE')", "a.py": "1", ".env.example": ""})
        self.assertIn("FIXTURE", scan(d).used_vars)
        self.assertNotIn("FIXTURE", scan(d, exclude=["tests"]).used_vars)


class CliTests(unittest.TestCase):
    def test_exit_codes(self):
        bad = make({"a.py": "os.getenv('NEW_ONE')", ".env.example": ""})
        good = make({"a.py": "os.getenv('NEW_ONE')", ".env.example": "NEW_ONE=\n"})
        self.assertEqual(main(["check", str(bad)]), 1)
        self.assertEqual(main(["check", str(good)]), 0)

    def test_strict_warnings(self):
        d = make({"a.py": "x=1", ".env.example": "UNUSED=\n"})
        self.assertEqual(main(["check", str(d)]), 0)
        self.assertEqual(main(["check", str(d), "--strict"]), 1)

    def test_init_creates_and_refuses_overwrite(self):
        d = make({"a.py": "os.getenv('B_VAR'); os.getenv('A_VAR')"})
        self.assertEqual(main(["init", str(d)]), 0)
        body = (d / ".env.example").read_text()
        self.assertTrue(body.startswith("# Variables this project reads"))
        self.assertTrue(body.endswith("A_VAR=\nB_VAR=\n"))
        self.assertEqual(main(["init", str(d)]), 2)
        self.assertEqual(main(["init", str(d), "--force"]), 0)

    def test_json_output_via_subprocess(self):
        d = make({"a.py": "os.getenv('Z_VAR')", ".env.example": ""})
        p = subprocess.run([sys.executable, "-m", "envguard", "check", str(d), "--json"],
                           capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(p.returncode, 1)
        data = json.loads(p.stdout)
        self.assertEqual(data["errors"], 1)
        self.assertEqual(data["findings"][0]["kind"], "missing")

    def test_bad_path(self):
        self.assertEqual(main(["check", "/no/such/dir"]), 2)


if __name__ == "__main__":
    unittest.main()


def _git(d, *args):
    subprocess.run(["git", *args], cwd=d, check=True, capture_output=True)


class TrackedEnvTests(unittest.TestCase):
    def _repo(self, files, track):
        d = make(files)
        _git(d, "init", "-q")
        _git(d, "add", "-f", *track)
        return d

    def test_tracked_env_is_flagged_even_when_ignored(self):
        d = self._repo({".env": "A=1\n", ".gitignore": ".env\n"}, [".env"])
        kinds = [(f.kind, f.file) for f in scan(d).findings]
        self.assertIn(("tracked", ".env"), kinds)
        self.assertNotIn(("gitignore", ".env"), kinds)

    def test_untracked_ignored_env_is_clean(self):
        d = self._repo({".env": "A=1\n", ".gitignore": ".env\n", "x.txt": "x"}, ["x.txt"])
        self.assertEqual([f for f in scan(d).findings if f.kind in ("tracked", "gitignore")], [])

    def test_untracked_unignored_env_still_gets_gitignore_error(self):
        d = self._repo({".env": "A=1\n", "x.txt": "x"}, ["x.txt"])
        self.assertIn(("gitignore", ".env"), [(f.kind, f.file) for f in scan(d).findings])

    def test_tracked_env_in_subdir_and_variant(self):
        d = self._repo({"api/.env.production": "A=1\n", ".gitignore": ".env*\n"},
                       ["api/.env.production"])
        self.assertIn(("tracked", "api/.env.production"),
                      [(f.kind, f.file) for f in scan(d).findings])

    def test_tracked_template_is_fine(self):
        d = self._repo({".env.example": "A=\n"}, [".env.example"])
        self.assertEqual([f for f in scan(d).findings if f.kind == "tracked"], [])

    def test_no_git_repo_does_not_crash(self):
        d = make({".env": "A=1\n"})
        self.assertEqual([f for f in scan(d).findings if f.kind == "tracked"], [])

    def test_cli_exits_nonzero_on_tracked_env(self):
        d = self._repo({".env": "A=1\n"}, [".env"])
        self.assertEqual(main(["check", str(d), "--no-secrets"]), 1)
