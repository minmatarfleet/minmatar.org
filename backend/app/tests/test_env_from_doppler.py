"""
``scripts/env_from_doppler.py``: deploys write the production env files from
Doppler, and keep the file on disk when Doppler can't be reached.

A stand-in ``doppler`` on PATH answers the download.
"""

import json
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase

REPO = Path(settings.BASE_DIR).parent
SCRIPT = REPO / "scripts" / "env_from_doppler.py"


@skipUnless(SCRIPT.exists(), "scripts/ is outside the image")
@skipUnless(shutil.which("bash"), "needs bash")
class EnvFromDopplerTests(SimpleTestCase):
    def setUp(self):
        # Closed in tearDown.
        self._tmp = (
            tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        )
        self.tmp = Path(self._tmp.name)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.token = self.tmp / "project.token"
        self.token.write_text("dp.st.test\n")
        self.out = self.tmp / ".env"
        self.seen_token = self.tmp / "seen-token"

    def tearDown(self):
        self._tmp.cleanup()

    def fake_doppler(self, stdout: str = "", exit_code: int = 0) -> None:
        path = self.bin / "doppler"
        path.write_text(
            "#!/usr/bin/env bash\n"
            f'printf %s "$DOPPLER_TOKEN" > "{self.seen_token}"\n'
            f"cat <<'OUT'\n{stdout}\nOUT\n"
            f"exit {exit_code}\n"
        )
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def run_script(self) -> subprocess.CompletedProcess:
        env = {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}",
        }
        env.pop("DOPPLER_TOKEN", None)
        return subprocess.run(
            ["python3", str(SCRIPT), str(self.token), str(self.out)],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def test_writes_the_config_sorted_with_a_header(self):
        self.fake_doppler(
            json.dumps(
                {
                    "SECRET_KEY": "abc",
                    "DEBUG": "False",
                    "DOPPLER_CONFIG": "prd",
                }
            )
        )
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        text = self.out.read_text()
        self.assertTrue(text.startswith("# Generated from Doppler"))
        self.assertIn("Edit secrets in Doppler", text)
        body = [line for line in text.splitlines() if not line.startswith("#")]
        self.assertEqual(body, ["DEBUG=False", "SECRET_KEY=abc"])
        self.assertEqual(stat.S_IMODE(self.out.stat().st_mode), 0o640)

    def test_uses_the_token_from_the_file(self):
        self.fake_doppler(json.dumps({"A": "1"}))
        self.run_script()
        self.assertEqual(self.seen_token.read_text(), "dp.st.test")

    def test_keeps_the_previous_file(self):
        self.out.write_text("A=old\n")
        self.fake_doppler(json.dumps({"A": "new"}))
        self.run_script()
        self.assertEqual((self.tmp / ".env.prev").read_text(), "A=old\n")
        self.assertIn("A=new", self.out.read_text())

    def test_unchanged_config_leaves_the_file_alone(self):
        self.fake_doppler(json.dumps({"A": "1"}))
        self.run_script()
        self.run_script()
        self.assertFalse((self.tmp / ".env.prev").exists())
        self.assertIn("matches Doppler", self.run_script().stdout)

    def test_doppler_down_keeps_the_file_on_disk(self):
        self.out.write_text("A=old\n")
        self.fake_doppler("", exit_code=1)
        result = self.run_script()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.out.read_text(), "A=old\n")
        self.assertIn("keeping", result.stderr)

    def test_no_token_file_keeps_the_file_on_disk(self):
        self.token.unlink()
        self.out.write_text("A=old\n")
        result = self.run_script()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.out.read_text(), "A=old\n")

    def test_empty_config_keeps_the_file_on_disk(self):
        self.out.write_text("A=old\n")
        self.fake_doppler(json.dumps({"DOPPLER_PROJECT": "x"}))
        self.assertEqual(self.run_script().returncode, 0)
        self.assertEqual(self.out.read_text(), "A=old\n")

    def test_unsafe_value_is_refused_by_name_without_its_value(self):
        self.out.write_text("A=old\n")
        self.fake_doppler(
            json.dumps({"GOOD": "ok", "BAD": "pa$$word", "SPACED": " x"})
        )
        result = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn("BAD", result.stderr)
        self.assertIn("SPACED", result.stderr)
        self.assertNotIn("pa$$word", result.stderr + result.stdout)
        self.assertEqual(self.out.read_text(), "A=old\n")

    def test_double_quotes_and_spaces_are_single_quoted(self):
        self.fake_doppler(
            json.dumps({"DATE_FORMAT": '{"day": "2-digit"}', "PLAIN": "x"})
        )
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        text = self.out.read_text()
        self.assertIn("""DATE_FORMAT='{"day": "2-digit"}'""", text)
        self.assertIn("PLAIN=x\n", text)

    def test_single_quote_is_refused(self):
        self.fake_doppler(json.dumps({"QUOTED": "it's"}))
        result = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn("QUOTED", result.stderr)
