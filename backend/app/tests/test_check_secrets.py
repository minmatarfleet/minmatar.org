"""scripts/check_secrets.py: pull requests can't add a secret to the public
repository. It reads the repo checkout, so it skips inside the backend
image."""

import importlib.util
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "check_secrets.py"

# Lookalikes built at run time, so this file holds no secret-shaped line.
WEBHOOK = "https://discord.com/api/webhooks/" + "1" * 18 + "/" + "aB3_" * 17
JWT = "eyJ" + "a" * 20 + ".eyJ" + "b" * 30 + "." + "c" * 43
BOT_TOKEN = "M" + "x" * 25 + "." + "y" * 6 + "." + "z" * 30
PEM_HEADER = "-----BEGIN " + "EC PRIVATE KEY-----"


def _load():
    spec = importlib.util.spec_from_file_location("check_secrets", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # Registered first: dataclasses look their module up while loading.
    sys.modules["check_secrets"] = module
    spec.loader.exec_module(module)
    return module


def _patch(*added: str) -> str:
    lines = "".join(f"+{line}\n" for line in added)
    return (
        "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n"
        f"@@ -0,0 +1,{len(added)} @@\n{lines}"
    )


@unittest.skipUnless(SCRIPT.exists(), "scripts/ is outside the image")
class CheckSecretsTests(unittest.TestCase):
    def setUp(self):
        self.check = _load()

    def rules(self, *added):
        return [f.rule for f in self.check.scan_patch(_patch(*added))]

    def test_finds_each_kind_without_printing_it(self):
        found = self.check.scan_patch(
            _patch(
                f'URL = "{WEBHOOK}"',
                PEM_HEADER,
                f"token = '{JWT}'",
                f"BOT={BOT_TOKEN}",
            )
        )
        self.assertEqual(
            [f.rule for f in found],
            [
                "Discord webhook URL",
                "private key",
                "signed JWT",
                "Discord bot token",
            ],
        )
        self.assertEqual(found[2].where, "app.py:3")
        for finding in found:
            self.assertNotIn(JWT, finding.where)

    def test_a_key_header_named_in_prose_is_not_a_key(self):
        self.assertEqual(self.rules(f"# the file starts {PEM_HEADER}"), [])

    def test_ordinary_code_passes(self):
        self.assertEqual(
            self.rules(
                "WEBHOOK = os.environ['DISCORD_WEBHOOK']",
                "url = f'https://discord.com/api/webhooks/{id}/{token}'",
            ),
            [],
        )

    def test_allow_marker_skips_a_lookalike(self):
        self.assertEqual(
            self.rules(f"FIXTURE = '{JWT}'  # secret-scan: allow"), []
        )

    def test_removed_lines_are_not_findings(self):
        patch = (
            "--- a/app.py\n+++ b/app.py\n@@ -1 +0,0 @@\n"
            f"-URL = '{WEBHOOK}'\n"
        )
        self.assertEqual(self.check.scan_patch(patch), [])
