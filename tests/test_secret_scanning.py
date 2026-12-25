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


class ModernTokenTests(unittest.TestCase):
    """Token formats issued by services that envguard did not recognise."""

    CASES = {
        "npm token": "//registry.npmjs.org/:_authToken=npm_" + "a1B2c3D4e5f6" * 3,
        "SendGrid API key": 'SENDGRID = "SG.' + "Ab1_" * 5 + "Ab." + "Cd2-" * 10 + "Cd2" + '"',
        "Anthropic API key": 'ANTHROPIC = "sk-ant-api03-' + "Q7x_" * 12 + '"',
        "OpenAI project key": 'OPENAI = "sk-proj-' + "T9z_" * 14 + '"',
        "Telegram bot token": 'BOT = "5123456789:AA' + "Hk3_" * 8 + 'H"',
        "GitLab personal access token": 'GITLAB = "glpat-' + "aB3dE5gH7jK9mN2pQ4sT" + '"',
        "Hugging Face token": 'HF = "hf_' + "aB3dE5gH7jK9mN2pQ4sT6vW8xY0zA2cD4e" + '"',
        "Shopify access token": 'SHOPIFY = "shpat_' + "0123456789abcdef" * 2 + '"',
        "DigitalOcean token": 'DO = "dop_v1_' + "0123456789abcdef" * 4 + '"',
        "Twilio API key": 'TWILIO = "SK' + "0123456789abcdef" * 2 + '"',
        "Discord bot token": 'DISCORD = "M' + "a1B2c3D4e5f6g7H8i9J0k1L" + ".Ab1Cd2." + "x" * 27 + '"',
        "Resend API key": 'RESEND = "re_' + "a1B2c3D4e5f6g7H8i9J0k1L2m" + '"',
        "Azure storage account key": ('CONN = "DefaultEndpointsProtocol=https;AccountName=acct;'
                                      'AccountKey=' + "aB3dE5gH7jK9mN2pQ4sT6vW8xY0zA2cD4eF6gH8j" + '=;"'),
    }

    def test_modern_tokens_are_reported(self):
        for label, line in self.CASES.items():
            with self.subTest(label=label):
                d = make({"app.py": line + chr(10)})
                secrets = [f for f in scan(d).findings if f.kind == "secret"]
                self.assertEqual(len(secrets), 1, line)
                self.assertIn(label, secrets[0].message)

    def test_lookalikes_are_not_reported(self):
        # Wrong length or wrong shape: these are not live credentials.
        lines = [
            'a = "npm_short"',
            'b = "SG.not-a-sendgrid-key"',
            'c = "sk-ant-tooshort"',
            'd = "1234:AAtoo-short"',
            'e = "re_tooshort"',
            'f = "Mabc.def.ghi"',
            'e = "sk-proj-placeholder"',
            'f = "glpat-short"',
            'g = "hf_tooshort"',
            'h = "shpat_notahexvalue"',
            'i = "dop_v1_short"',
            'j = "SKnothex"',
        ]
        d = make({"app.py": chr(10).join(lines) + chr(10), ".env.example": "NPM_TOKEN=" + chr(10)})
        self.assertEqual([f for f in scan(d).findings if f.kind == "secret"], [])


class MultipleSecretsOnOneLineTests(unittest.TestCase):
    def test_each_format_on_the_line_is_reported(self):
        line = 'AWS_KEY = "AKIAIOSFODNN7EXAMPLE"; GH = "ghp_' + "a1B2c3D4e5" * 4 + '"' + chr(10)
        d = make({"app.py": line})
        messages = [f.message for f in scan(d).findings if f.kind == "secret"]
        self.assertEqual(len(messages), 2)
        self.assertTrue(any("AWS access key" in m for m in messages))
        self.assertTrue(any("GitHub token" in m for m in messages))

    def test_a_named_assignment_is_not_double_reported(self):
        # the pattern already identifies it; the entropy heuristic must not add a second finding
        d = make({"app.py": 'password = "AKIAIOSFODNN7EXAMPLE"' + chr(10)})
        secrets = [f for f in scan(d).findings if f.kind == "secret"]
        self.assertEqual(len(secrets), 1)


if __name__ == "__main__":
    unittest.main()


class ConnectionStringTests(unittest.TestCase):
    """A password inside a URL: the variable name is usually just DATABASE_URL."""

    def test_a_password_in_a_url_is_reported(self):
        d = make({".env.example": "", "db.py":
                  'DATABASE_URL = "postgres://admin:hunter2pass@db.local:5432/app"' + chr(10)})
        secrets = [f for f in scan(d).findings if f.kind == "secret"]
        self.assertEqual(len(secrets), 1)
        self.assertIn("connection string", secrets[0].message)

    def test_a_placeholder_password_is_not_reported(self):
        d = make({".env.example": "", "db.py":
                  'DATABASE_URL = "postgres://user:${DB_PASS}@db.local/app"' + chr(10)})
        self.assertEqual([f for f in scan(d).findings if f.kind == "secret"], [])

    def test_a_url_without_credentials_is_not_reported(self):
        d = make({".env.example": "", "api.py":
                  'BASE = "https://api.example.com/v1/items"' + chr(10)})
        self.assertEqual([f for f in scan(d).findings if f.kind == "secret"], [])
