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

    def website_change(self, returncode, output=""):
        """A branch that changes the website, whose checks end like this."""
        self.script.changed_files.return_value = ["frontend/app/src/gone.ts"]
        return self.patch(
            self.script.subprocess,
            "run",
            return_value=mock.Mock(
                returncode=returncode, stdout=output, stderr=""
            ),
        )

    def test_failing_website_checks_open_nothing(self):
        run = self.website_change(1, "ci_local: failed\n  rust-browser")
        code, _, err = self.run_script("--title", "Fix it")
        self.assertEqual(code, 1)
        self.assertIn("rust-browser", err)
        self.api.assert_not_called()
        command = run.call_args.args[0]
        self.assertIn("frontend-tests,frontend-types,rust-browser", command)
        self.assertIn("origin/main", command)

    def test_passing_website_checks_open_the_pull_request(self):
        self.website_change(0)
        code, out, _ = self.run_script("--title", "Fix it")
        self.assertEqual((code, out), (0, "https://pr/7\n"))

    def test_website_checks_wait_for_a_good_description(self):
        run = self.website_change(0)
        self.check_body.return_value = (False, "- Frontend review missing")
        self.assertEqual(self.run_script("--title", "Fix it")[0], 1)
        run.assert_not_called()

    def test_website_checks_are_skipped_when_nothing_needs_them(self):
        run = self.website_change(1)
        for args in (
            ("--title", "Wip", "--draft"),
            ("--edit", "7"),
            ("--title", "Fix it", "--no-tests"),
        ):
            with self.subTest(args=args):
                self.assertEqual(self.run_script(*args)[0], 0)
        self.script.changed_files.return_value = ["backend/app/gone.py"]
        self.assertEqual(self.run_script("--title", "Fix it")[0], 0)
        run.assert_not_called()

    def test_website_checks_need_no_virtualenv(self):
        ci_local = self.script.ci_local
        self.assertTrue(ci_local.only_frontend("frontend-types,rust-browser"))
        self.assertFalse(ci_local.only_frontend("frontend-types,test-plan"))
        self.assertFalse(ci_local.only_frontend(None))

    def test_stories_are_limited_to_the_change_unless_all_are_asked(self):
        def stories(**kwargs):
            checks = self.script.ci_local.plan(
                ["frontend/app/src/components/blocks/Button.astro"],
                kwargs.get("run_all", False),
                kwargs.get("rust", False),
                {},
                False,
                "origin/main",
            )
            check = next(c for c in checks if c.name == "rust-browser")
            return check.steps[0][1]

        self.assertEqual(stories(), "RUST_STORIES=--changed=origin/main")
        self.assertEqual(stories(rust=True), "RUST_STORIES=")

    def test_a_pass_is_recorded_before_the_other_checks_end(self):
        ci_local = self.script.ci_local
        recorded = []
        self.patch(
            ci_local,
            "_save_cache",
            side_effect=lambda tree, names: recorded.append((tree, names)),
        )

        def run_check(check, log_dir):
            if check.name == "rust-browser":
                raise KeyboardInterrupt  # the client's time limit
            ok = check.name == "frontend-types"
            return ci_local.Result(check, ok, 1.0, "", "")

        self.patch(ci_local, "run_check", side_effect=run_check)
        checks = [
            ci_local.Check("frontend-types", ".", [], ""),
            ci_local.Check("frontend-tests", ".", [], ""),
            ci_local.Check(
                "rust-browser", ".", [], "", before="frontend-tests"
            ),
        ]
        with self.assertRaises(KeyboardInterrupt):
            ci_local.run(checks, self.root, "tree")
        self.assertEqual(recorded, [("tree", ["frontend-types"])])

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
