# envguard

Catch environment variable drift and leaked secrets before they ship.

A small, zero-dependency CLI that answers three questions every project eventually gets wrong:

1. **Is every env var my code reads documented in `.env.example`?** (new teammates and deploys break on missing vars)
2. **Is anything in `.env.example` dead?** (stale config nobody remembers)
3. **Did a real secret or an un-ignored `.env` slip into the repo?**

![envguard output](docs/1-demo.png)

## Why

"Works on my machine" is very often a missing environment variable. Existing secret scanners look for leaks but do not compare your code against your `.env.example`. envguard does both in one fast pass, and exits non-zero so it can block a bad commit or CI run.

## Install

```bash
git clone https://github.com/Cybersec-001/envguard.git
cd envguard
pip install .
```

Python 3.9+, no third-party packages.

## Usage

```bash
envguard check .                 # scan the current project
envguard check . --json          # machine-readable output
envguard check . --strict        # warnings fail the run too
envguard check . --exclude tests --ignore LOG_LEVEL
envguard init .                  # generate .env.example from variables found in code
```

Exit codes: `0` clean, `1` problems found, `2` bad usage.

## What it detects

| Check | Severity | Example |
|-------|----------|---------|
| Variable used in code, missing from `.env.example` | error | `os.getenv("REDIS_URL")` |
| Variable in `.env.example`, never used | warning | `OLD_FLAG=` |
| `.env` / `.env.*` tracked by Git, or not covered by `.gitignore` | error | `.env` already committed, or missing from `.gitignore` |
| Known secret formats (AWS, GitHub, GitLab, Slack, Stripe, Google, npm, SendGrid, Anthropic, OpenAI, Hugging Face, Shopify, DigitalOcean, Twilio, Telegram, Discord, Resend, JWT, private keys, Azure storage keys, passwords inside connection strings) | error | `AKIA...` |
| Hard-coded high-entropy value in `password` / `token` / `api_key` assignments | error | `API_KEY = "x9Kq..."` |
| Key declared more than once in `.env.example` | warning | duplicate `DATABASE_URL=` lines |
| Template cannot be read | error | `.env.example` with no read permission |

Reads env vars from Python (`os.getenv`, `os.environ[...]`, `os.environ.get`), JavaScript/TypeScript (`process.env.X`, `import.meta.env.X`), Go (`os.Getenv`), Rust (`env::var`), Ruby (`ENV[...]`), PHP/others (`getenv(...)`), and shell scripts (`$VAR` / `${VAR}` in `.sh` files). `${VAR}` references in compose
files and other YAML count as usage too. Skips `node_modules`, `.git`, virtualenvs and build folders.

## Use in CI

```yaml
- run: pip install .
- run: envguard check . --exclude tests
```

or as a pre-commit hook: `.git/hooks/pre-commit` -> `envguard check .`

## Develop

```bash
python -m unittest discover -s tests -v
```

## Limitations

Pattern based, so it cannot see variables read through dynamic names (`os.getenv(name)`). Secret detection is heuristic: review findings, and use `--ignore` / `--exclude` for false positives. The `.env` check asks Git which files it tracks and also reads `.gitignore` patterns. It does not search history, so a `.env` that was committed once and later removed is not found.

## License

MIT
