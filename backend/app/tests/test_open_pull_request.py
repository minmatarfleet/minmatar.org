"""scripts/open_pull_request.py: the hooks' checks for clients without hooks.

It reads the repo checkout, so it skips when only `backend/` is present (the
backend Docker image).
"""

import contextlib
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/open_pull_request.py"


@unittest.skipUnless(SCRIPT.exists(), "needs the full repository checkout")
class OpenPullRequestTest(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("open_pr", SCRIPT)
        self.script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.script)
        self.addCleanup(mock.patch.stopall)
        self.root = Path(tempfile.mkdtemp())
        self.body_file = self.root / "body.md"
        self.body_file.write_text("the description")
        self.api = self.patch(
            self.script,
            "_api",
            return_value={"html_url": "https://pr/7", "draft": False},
        )
        self.patch(self.script, "_git", return_value="my-branch")
        self.patch(self.script, "changed_files", return_value=[])
        self.patch(self.script.issue_claims, "repo_slug", return_value="o/r")
        self.check_body = self.patch(
            self.script.agent_hooks, "_check_body", return_value=(True, "")
        )

    def patch(self, target, name, **kwargs):
        return mock.patch.object(target, name, **kwargs).start()

    def run_script(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = self.script.main(
                ["--body-file", str(self.body_file), *args]
            )
        return code, out.getvalue(), err.getvalue()

    def test_opens_a_checked_pull_request(self):
        code, out, _ = self.run_script("--title", "Fix it")
        self.assertEqual((code, out), (0, "https://pr/7\n"))
        self.api.assert_called_once_with(
            "repos/o/r/pulls",
            "POST",
            {
                "title": "Fix it",
                "head": "my-branch",
                "base": "main",
                "body": "the description",
                "draft": False,
            },
        )

    def test_a_failing_description_opens_nothing(self):
        self.check_body.return_value = (False, "- Frontend review missing")
        code, _, err = self.run_script("--title", "Fix it")
        self.assertEqual(code, 1)
        self.assertIn("Frontend review missing", err)
        self.api.assert_not_called()

    def test_a_lint_error_opens_nothing(self):
        (self.root / "a.py").write_text("import os\n")
        self.patch(self.script, "ROOT", new=self.root)
        self.script.changed_files.return_value = ["a.py", "deleted.py"]
        self.patch(
            self.script.agent_hooks,
            "post_edit",
            return_value=("a.py:1:1: F401", True),
        )
        code, _, err = self.run_script("--title", "Fix it")
        self.assertEqual(code, 1)
        self.assertIn("F401", err)
        self.api.assert_not_called()

    def test_a_reformatted_file_has_to_be_committed(self):
        path = self.root / "a.py"
        path.write_text("x=1\n")
        self.patch(self.script, "ROOT", new=self.root)

        def black(name):
            Path(name).write_text("x = 1\n", encoding="utf-8")
            return None, False

        self.patch(self.script.agent_hooks, "post_edit", side_effect=black)
        (problem,) = self.script.lint(["a.py"])
        self.assertIn("Commit and push", problem)
        self.assertEqual(self.script.lint(["a.py"]), [])

    def test_a_draft_skips_the_description_check(self):
        code, _, _ = self.run_script("--title", "Wip", "--draft")
        self.assertEqual(code, 0)
        self.check_body.assert_not_called()
        self.assertTrue(self.api.call_args.args[2]["draft"])

    def test_edit_changes_only_the_description(self):
        code, _, _ = self.run_script("--edit", "7")
        self.assertEqual(code, 0)
        self.check_body.assert_called_once()
        self.api.assert_called_with(
            "repos/o/r/pulls/7", "PATCH", {"body": "the description"}
        )

    def test_check_only_sends_nothing(self):
        code, _, _ = self.run_script("--check-only")
        self.assertEqual(code, 0)
        self.check_body.assert_called_once()
        self.api.assert_not_called()

    def test_a_refusal_from_github_is_shown(self):
        self.api.side_effect = subprocess.CalledProcessError(
            1, ["gh", "api"], stderr="No commits between main and my-branch"
        )
        code, _, err = self.run_script("--title", "Fix it")
        self.assertEqual(code, 1)
        self.assertIn("No commits between", err)

    def test_opening_needs_a_title(self):
        with self.assertRaises(SystemExit):
            self.run_script()
