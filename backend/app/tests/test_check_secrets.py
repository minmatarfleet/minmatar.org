"""scripts/check_secrets.py: pull requests can't add a secret to the public
repository. It reads the repo checkout, so it skips inside the backend
image."""

import contextlib
import importlib.util
import io
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "check_secrets.py"
# A full checkout (not the backend image): there the script must exist.
HAS_REPO = (REPO / "scripts" / "check_pull_request.py").exists()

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


@unittest.skipUnless(HAS_REPO, "scripts/ is outside the image")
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
        removed = (
            "--- a/app.py\n+++ b/app.py\n@@ -1 +0,0 @@\n"
            f"-URL = '{WEBHOOK}'\n"
        )
        self.assertEqual(self.check.scan_patch(removed), [])

    def test_main_names_the_place_but_never_prints_the_value(self):
        found = self.check.scan_patch(_patch(f"token = '{JWT}'"))
        out, err = io.StringIO(), io.StringIO()
        with patch.object(self.check, "scan_base", return_value=found):
            with contextlib.redirect_stdout(out):
                with contextlib.redirect_stderr(err):
                    status = self.check.main(["--base", "origin/main"])
        self.assertEqual(status, 1)
        self.assertIn("app.py:1: looks like a signed JWT", out.getvalue())
        printed = out.getvalue() + err.getvalue()
        self.assertNotIn(JWT[:20], printed)
        self.assertNotIn(JWT[-20:], printed)

    def test_line_numbers_follow_each_hunk_and_file(self):
        patch_text = (
            "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
            "@@ -3,0 +4,2 @@\n+x = 1\n+y = 2\n"
            "@@ -10 +12 @@\n-old\n\\ No newline at end of file\n"
            f"+URL = '{WEBHOOK}'\n"
            "diff --git a/b.py b/b.py\n--- a/b.py\n+++ b/b.py\n"
            f"@@ -0,0 +1 @@\n+{BOT_TOKEN}\n"
        )
        found = self.check.scan_patch(patch_text)
        self.assertEqual([f.where for f in found], ["a.py:12", "b.py:1"])

    def test_an_added_line_starting_with_plus_signs_is_scanned(self):
        patch_text = (
            "--- a/a.py\n+++ b/a.py\n@@ -0,0 +1,2 @@\n"
            "+++ looks like a header\n"
            f"+{BOT_TOKEN}\n"
        )
        found = self.check.scan_patch(patch_text)
        self.assertEqual([f.where for f in found], ["a.py:2"])
