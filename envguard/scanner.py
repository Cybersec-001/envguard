"""Core scanning logic for envguard. Standard library only."""
from __future__ import annotations

import fnmatch
import math
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "dist",
             "build", ".next", ".idea", ".vscode", "target", ".tox", ".mypy_cache"}
CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte",
            ".astro", ".go", ".rb",
            ".php", ".java", ".kt", ".rs", ".sh", ".c", ".h", ".cpp", ".hpp", ".cs",
            ".ex", ".exs", ".swift", ".dart"}
JS_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro"}
CONFIG_EXT = {".yml", ".yaml"}
MAX_FILE_BYTES = 1_000_000
ENV_TEMPLATES = (".env.example", ".env.sample", ".env.template", ".env.dist")

# (language-agnostic) patterns that read an environment variable by name
USAGE_PATTERNS = [
    re.compile(r"""os\.environ\.get\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]"""),
    re.compile(r"""os\.environ\[\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]\s*\]"""),
    re.compile(r"""os\.getenv\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]"""),
    re.compile(r"""process\.env\.([A-Za-z_][A-Za-z0-9_]*)"""),
    re.compile(r"""process\.env\?\.([A-Za-z_][A-Za-z0-9_]*)"""),
    re.compile(r"""process\.env\[\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]\s*\]"""),
    re.compile(r"""import\.meta\.env\.([A-Za-z_][A-Za-z0-9_]*)"""),
    re.compile(r"""Deno\.env\.get\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]"""),
    re.compile(r"""os\.Getenv\(\s*"([A-Za-z_][A-Za-z0-9_]*)"\s*\)"""),
    re.compile(r"""os\.LookupEnv\(\s*"([A-Za-z_][A-Za-z0-9_]*)"\s*\)"""),
    re.compile(r"""ENV\[\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]\s*\]"""),
    re.compile(r"""ENV\.fetch\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]"""),
    re.compile(r"""Environment\.GetEnvironmentVariable\(\s*"([A-Za-z_][A-Za-z0-9_]*)"\s*\)"""),
    re.compile(r"""System\.get_env\(\s*"([A-Za-z_][A-Za-z0-9_]*)"\s*[,)]"""),
    re.compile(r"""\.environment\[\s*"([A-Za-z_][A-Za-z0-9_]*)"\s*\]"""),
    re.compile(r"""getenv\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]\s*\)"""),
    re.compile(r"""environ\.get\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]"""),
    re.compile(r"""environ\.pop\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]"""),
    re.compile(r"""environ\.setdefault\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]"""),
    re.compile(r"""environ\[\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]\s*\]"""),
    re.compile(r"""env::var\(\s*"([A-Za-z_][A-Za-z0-9_]*)"\s*\)"""),
    re.compile(r"""(?:option_)?env!\(\s*"([A-Za-z_][A-Za-z0-9_]*)"\s*\)"""),
]

# Shell variable expansions ($VAR / ${VAR}); applied only to .sh files.
SHELL_USAGE_PATTERNS = [
    re.compile(r"""\$\{([A-Za-z_][A-Za-z0-9_]*)[^}]*\}"""),
    re.compile(r"""\$([A-Za-z_][A-Za-z0-9_]*)"""),
    re.compile(r"""\bprintenv\s+([A-Za-z_][A-Za-z0-9_]*)"""),
]
# ${VAR} references in compose files, CI config and other YAML. Compose is the
# usual place an env var is read outside code, so those names count as used.
CONFIG_USAGE_PATTERNS = [
    re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)[^}]*\}"),
]
# Variables every runtime provides; never worth declaring.
BUILTIN_VARS = {"PATH", "HOME", "USER", "PWD", "SHELL", "LANG", "TERM", "TMPDIR",
                "NODE_ENV", "PYTHONPATH", "CI", "HOSTNAME", "TZ", "DEBUG"}

SECRET_PATTERNS = {
    "AWS access key id": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "GitHub fine-grained token": re.compile(r"\bgithub_pat_[A-Za-z0-9_]{50,}\b"),
    "Slack token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    "Stripe live key": re.compile(r"\b[sr]k_live_[0-9A-Za-z]{20,}\b"),
    "Private key block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "JWT": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    "npm token": re.compile(r"\bnpm_[A-Za-z0-9]{36}\b"),
    "SendGrid API key": re.compile(r"\bSG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}\b"),
    "Anthropic API key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{32,}\b"),
    "OpenAI project key": re.compile(r"\bsk-(?:proj|svcacct)-[A-Za-z0-9_-]{32,}\b"),
    "Telegram bot token": re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b"),
    "GitLab personal access token": re.compile(r"\bglpat-[A-Za-z0-9_-]{20}\b"),
    "Hugging Face token": re.compile(r"\bhf_[A-Za-z0-9]{34}\b"),
    "Shopify access token": re.compile(r"\bshp(?:at|ca|pa|ss)_[0-9a-f]{32}\b"),
    "DigitalOcean token": re.compile(r"\bdop_v1_[0-9a-f]{64}\b"),
    "Twilio API key": re.compile(r"\bSK[0-9a-f]{32}\b"),
    "Discord bot token": re.compile(r"\b[MN][A-Za-z0-9]{23}\.[\w-]{6}\.[\w-]{27}\b"),
    "Resend API key": re.compile(r"\bre_[A-Za-z0-9_]{20,}\b"),
    "Azure storage account key": re.compile(r"\bAccountKey=[A-Za-z0-9+/]{40,}={0,2}"),
}
# A URL with a password in it: postgres://user:secret@host/db and friends. The
# variable name is often just DATABASE_URL, which the assignment heuristic below
# does not treat as a secret, so the shape of the value has to be checked.
CREDENTIAL_URL_RE = re.compile(
    r"""[a-zA-Z][a-zA-Z0-9+.\-]*://[^\s:/@'"]*:([^\s@'"]{8,})@""")
ASSIGN_RE = re.compile(
    r"""(?i)\b([A-Za-z0-9_]*(?:secret|password|passwd|token|api[_-]?key|private[_-]?key)[A-Za-z0-9_]*)\b\s*[:=]\s*['"]([^'"\s]{12,})['"]""")
PLACEHOLDER_RE = re.compile(
    r"(?i)(your|change|example|placeholder|xxx|<.*>|\$\{|\{\{|process\.env|os\.environ|getenv|todo|dummy|test|sample|\*\*\*)")


@dataclass
class Finding:
    kind: str          # missing | unused | secret | gitignore | tracked
    severity: str      # error | warning
    message: str
    file: str = ""
    line: int = 0

    def to_dict(self) -> dict:
        return {"kind": self.kind, "severity": self.severity,
                "message": self.message, "file": self.file, "line": self.line}


@dataclass
class Report:
    findings: list = field(default_factory=list)
    used_vars: dict = field(default_factory=dict)      # name -> first (file, line)
    declared_vars: set = field(default_factory=set)
    files_scanned: int = 0
    skipped_large: int = 0                              # files over MAX_FILE_BYTES, not read
    skipped_unreadable: int = 0                         # files that could not be decoded or opened
    skipped_large_files: list = field(default_factory=list)      # which files those were
    skipped_unreadable_files: list = field(default_factory=list)
    template: str = ""                                  # the file whose variables count as declared

    @property
    def errors(self) -> int:
        return sum(1 for f in self.findings if f.severity == "error")

    @property
    def warnings(self) -> int:
        return sum(1 for f in self.findings if f.severity == "warning")


_SHELL_SINGLE_QUOTED_RE = re.compile(r"'[^']*'")
_SHELL_ASSIGN_RE = re.compile(
    r"^\s*(?:(?:local|readonly|declare)\s+)?(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=")
_SHELL_FOR_RE = re.compile(r"\bfor\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\b")
_SHELL_COMMENT_RE = re.compile(r"(?:^|\s)#.*$")
_JS_DESTRUCTURE_RE = re.compile(
    r"""(?:const|let|var)\s*\{([^}]*)\}\s*=\s*(?:process\.env|import\.meta\.env)""")


def _shell_code(line: str) -> str:
    """The part of a shell line where $VAR actually expands.

    Single-quoted text and comments are literal to the shell, so a name
    written inside them is not a read of that variable. Double quotes do
    expand, so their contents stay, but a '#' inside them is not a comment.
    """
    out = []
    quote = None
    for index, char in enumerate(line):
        if quote == "'":
            if char == "'":
                quote = None
                out.append(char)
            else:
                out.append(" ")
            continue
        if char in "\"'":
            quote = None if quote == char else char
            out.append(char)
            continue
        if quote is None and char == "#" and (index == 0 or line[index - 1] in " \t;"):
            break
        out.append(char)
    return "".join(out)


def _shell_local_names(text: str) -> set:
    """Names the script sets itself, so they are not read from the environment.

    `for f in *.log` and `path=$HOME/logs` define their variables inside the
    script; flagging those as undeclared env vars is noise.
    """
    names = set()
    for line in text.splitlines():
        for pat in (_SHELL_ASSIGN_RE, _SHELL_FOR_RE):
            m = pat.search(_shell_code(line))
            if m:
                names.add(m.group(1))
    return names


def _js_destructured_env_names(line: str) -> list:
    """Names read out of process.env by destructuring.

    `const { API_URL, TOKEN: tok } = process.env` reads both API_URL and
    TOKEN, and `const { PORT = "80" } = process.env` reads PORT.
    """
    names = []
    for m in _JS_DESTRUCTURE_RE.finditer(line):
        for part in m.group(1).split(","):
            name = part.split(":")[0].split("=")[0].strip()
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                names.append(name)
    return names


def _declared_lines(path: Path) -> dict:
    """Line number of each key's first declaration, for pointing at it in a finding."""
    lines = {}
    # utf-8-sig: an editor that saved the file with a byte-order mark would
    # otherwise hide the first key behind it.
    for lineno, raw in enumerate(
            path.read_text(encoding="utf-8-sig", errors="ignore").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key = line.split("=", 1)[0].strip()
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            lines.setdefault(key, lineno)
    return lines


def parse_env_file_full(path: Path) -> tuple:
    """Parse KEY=VALUE lines; returns (mapping, duplicate keys).

    Ignores comments/blank lines and strips `export `. Later duplicates
    win, like python-dotenv; every key declared more than once is
    reported once in the second return value.
    """
    out = {}
    dupes = []
    for lineno, raw in enumerate(
            path.read_text(encoding="utf-8-sig", errors="ignore").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            if key in out and key not in [k for k, _ in dupes]:
                dupes.append((key, lineno))
            out[key] = value.strip().strip("'\"")
    return out, dupes


def parse_env_file(path: Path) -> dict:
    """Parse KEY=VALUE lines. Ignores comments/blank lines; strips `export `."""
    return parse_env_file_full(path)[0]


def shannon_entropy(s: str) -> float:
    if not s:
        return 0.0
    counts = {c: s.count(c) for c in set(s)}
    return -sum(n / len(s) * math.log2(n / len(s)) for n in counts.values())


def load_gitignore(root: Path) -> list:
    """Patterns from every .gitignore under root, as (base, pattern, negated).

    Git reads the .gitignore in each directory and applies its rules to the
    paths below that directory, so a nested file counts too. Patterns are kept
    in file order: git lets a later `!pattern` re-include what an earlier line
    excluded. The root file comes first, so a deeper file's rules win.
    """
    pats = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if d not in SKIP_DIRS and not is_virtualenv(Path(dirpath) / d))
        if ".gitignore" not in filenames:
            continue
        base = Path(dirpath).relative_to(root).as_posix()
        base = "" if base == "." else base + "/"
        for line in (Path(dirpath) / ".gitignore").read_text(
                encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            negated = line.startswith("!")
            if negated:
                line = line[1:].strip()
                if not line:
                    continue
            pats.append((base, line.rstrip("/").lstrip("/"), negated))
    return pats


def _pattern_matches(local: str, pattern: str) -> bool:
    """Does this git pattern match the path, or a directory on the way to it?

    A pattern with no slash in it - "scratch" from a "scratch/" line - applies
    to a directory of that name at any depth, so sub/scratch counts too.
    """
    if fnmatch.fnmatch(local, pattern) or fnmatch.fnmatch(local, pattern + "/*"):
        return True
    if "/" not in pattern:
        return any(fnmatch.fnmatch(part, pattern) for part in local.split("/")[:-1])
    return False


def is_ignored(rel: str, patterns: list) -> bool:
    """The last matching pattern wins, as it does for git itself.

    Each pattern is applied to the path relative to the directory that owns the
    .gitignore it came from. A bare (pattern, negated) pair still works and is
    read as if it came from the project root.
    """
    ignored = False
    for entry in patterns:
        if len(entry) == 3:
            base, pattern, negated = entry
        else:
            base, pattern, negated = "", entry[0], entry[1]
        if base and not rel.startswith(base):
            continue
        local = rel[len(base):] if base else rel
        name = os.path.basename(local)
        if fnmatch.fnmatch(name, pattern) or _pattern_matches(local, pattern):
            ignored = not negated
    return ignored


def git_tracked_files(root: Path):
    """Paths (relative to root, posix style) that Git tracks under root.

    Returns None when git is missing or root is not inside a work tree,
    so callers can tell "nothing tracked" from "could not ask".
    """
    try:
        out = subprocess.run(["git", "ls-files", "-z", "--", "."], cwd=root,
                             capture_output=True, check=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return {p for p in out.decode("utf-8", errors="replace").split("\0") if p}


def is_dockerfile(name: str) -> bool:
    """Dockerfile, Dockerfile.dev, Containerfile, app.dockerfile - all read env vars too."""
    return (name in ("Dockerfile", "Containerfile")
            or name.startswith(("Dockerfile.", "Containerfile."))
            or name.endswith(".dockerfile"))


def is_env_file(name: str) -> bool:
    return name == ".env" or (name.startswith(".env.") and name not in ENV_TEMPLATES)


def is_virtualenv(path: Path) -> bool:
    """True when this directory is a Python virtualenv, whatever it is called.

    `python -m venv env` is as common as `.venv`, and the fixed skip list only
    covers the usual names. Scanning a virtualenv reports every setting its
    third-party packages read, and takes a while doing it.
    """
    return ((path / "pyvenv.cfg").exists() or (path / "bin" / "activate").exists()
            or (path / "Scripts" / "activate").exists())


def iter_files(root: Path):
    """Every file under root, in path order.

    os.walk yields directory order, which differs between filesystems, so the
    names are sorted here: the same tree has to give the same report anywhere.
    """
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if d not in SKIP_DIRS and not is_virtualenv(Path(dirpath) / d))
        for fn in sorted(filenames):
            yield Path(dirpath) / fn


def _matches_exclude(rel: str, patterns) -> bool:
    """True when a path glob in `exclude` covers this relative path.

    fnmatch reads "**" as a plain "*", so a pattern written as "**/tests/*"
    only matched a nested folder and silently left the top-level tests/ in the
    scan. Strip the leading "**/" and try again, so the pattern means what the
    person writing it meant.
    """
    for pattern in patterns:
        for candidate in (pattern, pattern.rstrip("/") + "/*"):
            if fnmatch.fnmatch(rel, candidate):
                return True
            if candidate.startswith("**/") and fnmatch.fnmatch(rel, candidate[3:]):
                return True
    return False


def scan(root, example_name: str = ".env.example", check_secrets: bool = True,
         ignore_vars=(), exclude=()) -> Report:
    root = Path(root).resolve()
    report = Report()
    ignore = set(ignore_vars) | BUILTIN_VARS
    gitignore = load_gitignore(root)
    has_git = (root / ".git").exists() or (root / ".gitignore").exists()
    tracked = git_tracked_files(root) or set()

    example = root / example_name
    if not example.is_file():
        # A project may ship .env.sample or .env.template instead; read whichever exists.
        for candidate in ENV_TEMPLATES:
            if (root / candidate).is_file():
                example, example_name = root / candidate, candidate
                break
    template_readable = True
    if example.is_file():
        try:
            declared, duplicate_keys = parse_env_file_full(example)
        except OSError:
            # Saying so once is useful; taking the whole run down is not, and
            # the declared set is unknown, so the missing/unused checks are
            # skipped rather than turning into a pile of false errors.
            report.findings.append(Finding(
                "unreadable", "error", f"{example_name} could not be read", example_name))
            declared, duplicate_keys, template_readable = {}, [], False
        report.declared_vars = set(declared)
        for key, lineno in duplicate_keys:
            report.findings.append(Finding(
                "duplicate", "warning",
                f"{key} is declared more than once in {example_name}",
                example_name, lineno))

    for path in iter_files(root):
        rel = path.relative_to(root).as_posix()
        name = path.name
        if _matches_exclude(rel, exclude):
            continue

        # A path git already ignores is not going to be committed, so its
        # contents are not a leak and its reads are not part of the project.
        # .env files still get their tracked/ignored check below.
        if not is_env_file(name) and gitignore and is_ignored(rel, gitignore):
            continue

        # real .env files must not be tracked, and should be git-ignored
        if is_env_file(name):
            if rel in tracked:
                # .gitignore does not matter once Git already tracks the file
                report.findings.append(Finding(
                    "tracked", "error",
                    f"{rel} is tracked by Git; run 'git rm --cached {rel}' "
                    "and rotate any secrets it held", rel))
            elif has_git and not is_ignored(rel, gitignore):
                report.findings.append(Finding(
                    "gitignore", "error",
                    f"{rel} is not git-ignored; add '{name}' to .gitignore", rel))

        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                # Too big to read: say so instead of letting it pass unmentioned,
                # and name it so the person can tell which file was left out.
                report.skipped_large += 1
                report.skipped_large_files.append(rel)
                continue
            text = path.read_text(encoding="utf-8", errors="strict")
        except (UnicodeDecodeError, OSError):
            # Not text we can read: say so instead of letting it pass unmentioned.
            report.skipped_unreadable += 1
            report.skipped_unreadable_files.append(rel)
            continue
        report.files_scanned += 1
        is_template = name in ENV_TEMPLATES
        shell_locals = _shell_local_names(text) if path.suffix == ".sh" else set()

        for lineno, line in enumerate(text.splitlines(), 1):
            if path.suffix in CODE_EXT:
                for pat in USAGE_PATTERNS:
                    for m in pat.finditer(line):
                        var = m.group(1)
                        if var not in ignore:
                            report.used_vars.setdefault(var, (rel, lineno))
                if path.suffix == ".sh":
                    for pat in SHELL_USAGE_PATTERNS:
                        for m in pat.finditer(_shell_code(line)):
                            var = m.group(1)
                            if var not in ignore and var not in shell_locals:
                                report.used_vars.setdefault(var, (rel, lineno))
                if path.suffix in JS_EXT:
                    for var in _js_destructured_env_names(line):
                        if var not in ignore:
                            report.used_vars.setdefault(var, (rel, lineno))
            elif path.suffix in CONFIG_EXT or is_dockerfile(name):
                for pat in CONFIG_USAGE_PATTERNS:
                    for m in pat.finditer(line):
                        var = m.group(1)
                        if var not in ignore:
                            report.used_vars.setdefault(var, (rel, lineno))
            if check_secrets and not is_template:
                _scan_secrets(rel, lineno, line, report)

    for var, (rel, lineno) in (sorted(report.used_vars.items()) if template_readable else []):
        if var not in report.declared_vars:
            report.findings.append(Finding(
                "missing", "error",
                f"{var} is used in code but not declared in {example_name}", rel, lineno))
    if example.is_file() and template_readable:
        report.template = example_name
        declared_lines = _declared_lines(example)
        # A value like DATABASE_URL=postgres://${DB_HOST}/db reads DB_HOST, so a
        # key referenced from another declared value is used, not unused.
        referenced = set()
        for value in declared.values():
            referenced.update(CONFIG_USAGE_PATTERNS[0].findall(value))
        for var in sorted(report.declared_vars - set(report.used_vars) - ignore - referenced):
            report.findings.append(Finding(
                "unused", "warning",
                f"{var} is declared in {example_name} but never read in code",
                example_name, declared_lines.get(var, 0)))
    elif not example.is_file() and report.used_vars:
        if example.exists():
            # A directory (or other non-file) with the template's name is not a
            # missing template: init cannot fix it, and saying "not found" sent
            # people looking for a file that is right there.
            report.findings.append(Finding(
                "unreadable", "error",
                f"{example_name} exists but is not a regular file; point --example at a file",
                example_name))
        else:
            report.findings.append(Finding(
                "missing", "warning",
                f"{example_name} not found; run 'envguard init' to generate it", example_name))
    return report


def _scan_secrets(rel: str, lineno: int, line: str, report: Report) -> None:
    """Report every known format on the line, then stop before the entropy guess."""
    matched = False
    for label, pat in SECRET_PATTERNS.items():
        if pat.search(line):
            report.findings.append(Finding("secret", "error", f"Possible {label}", rel, lineno))
            matched = True
    if matched:
        return
    m = CREDENTIAL_URL_RE.search(line)
    if m and not PLACEHOLDER_RE.search(m.group(1)):
        report.findings.append(Finding(
            "secret", "error", "Password embedded in a connection string", rel, lineno))
        matched = True
    if matched:
        return
    m = ASSIGN_RE.search(line)
    if m and not PLACEHOLDER_RE.search(m.group(2)) and shannon_entropy(m.group(2)) >= 3.0:
        report.findings.append(Finding(
            "secret", "error", f"Hard-coded value assigned to '{m.group(1)}'", rel, lineno))


def render_example(report: Report) -> str:
    """The .env.example body: a short header, then every variable with an empty value."""
    names = sorted(set(report.used_vars) | set(report.declared_vars))
    header = "# Variables this project reads. Fill them in your own .env file; never commit that file."
    if not names:
        return header + "\n"
    return header + "\n" + "\n".join(f"{n}=" for n in names) + "\n"
