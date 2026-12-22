"""scripts/agent_hooks.py and scripts/ci_local.py: the agent CI hooks.

They read the repo checkout, so they skip when only `backend/` is present
(the backend Docker image).
"""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
SCRIPTS = REPO / "scripts"
HAS_REPO = (SCRIPTS / "agent_hooks.py").exists()


def _load(name):
    spec = importlib.util.spec_from_file_location(
        f"scripts_{name}", SCRIPTS / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    # dataclasses look the module up in sys.modules.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


HEREDOC_CREATE = """gh pr create --title "Fix it" --body "$(cat <<'EOF'
## Summary
Runs git push in the docs.
EOF
)\""""


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class PullRequestBodyTest(unittest.TestCase):
    def setUp(self):
        self.hooks = _load("agent_hooks")
        self.cwd = Path(tempfile.mkdtemp())

    def test_heredoc_body(self):
        body, _ = self.hooks.pr_body(HEREDOC_CREATE, self.cwd)
        self.assertEqual(body, "## Summary\nRuns git push in the docs.")

    def test_body_file(self):
        (self.cwd / "body.md").write_text("from file")
        body, _ = self.hooks.pr_body(
            "gh pr create --title x --body-file body.md", self.cwd
        )
        self.assertEqual(body, "from file")

    def test_body_file_written_by_the_same_command(self):
        (self.cwd / "body.md").write_text("stale")
        command = (
            "cat > body.md <<'EOF'\nfresh\nEOF\n"
            "gh pr create --title x --body-file body.md"
        )
        body, _ = self.hooks.pr_body(command, self.cwd)
        self.assertEqual(body, "fresh")

    def test_literal_body(self):
        body, _ = self.hooks.pr_body(
            "gh pr create -t x --body 'short text'", self.cwd
        )
        self.assertEqual(body, "short text")

    def test_shell_built_body_is_not_guessed(self):
        body, why = self.hooks.pr_body(
            'gh pr create -t x --body "$BODY"', self.cwd
        )
        self.assertIsNone(body)
        self.assertIn("shell", why)

    def test_no_body(self):
        body, _ = self.hooks.pr_body("gh pr create --fill", self.cwd)
        self.assertIsNone(body)


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class GateTest(unittest.TestCase):
    def setUp(self):
        self.hooks = _load("agent_hooks")
        self.body = mock.patch.object(
            self.hooks, "_check_body", return_value=(True, "")
        )
        self.body_mock = self.body.start()
        self.addCleanup(mock.patch.stopall)

    def gate(self, command):
        return self.hooks.gate(command, REPO)

    def test_ordinary_commands_pass_without_checks(self):
        for command in (
            "git status",
            "git commit -m 'git push later'",
            "echo gh pr create",
            "gh pr view 12",
            "gh pr edit 12 --add-label bug",
        ):
            self.assertIsNone(self.gate(command), command)

    def test_push_is_not_gated(self):
        # GitHub runs CI on the pull request; pushing never waits on it.
        with mock.patch.object(self.hooks.subprocess, "run") as run:
            for command in (
                "git push -u origin HEAD",
                "cd backend && git push",
                "git -C /tmp push origin HEAD",
            ):
                self.assertIsNone(self.gate(command), command)
            run.assert_not_called()

    def test_heredoc_text_is_not_a_command(self):
        command = HEREDOC_CREATE.replace("gh pr create", "gh pr edit 5")
        mock.patch.object(self.hooks, "_is_draft", return_value=False).start()
        self.assertIsNone(self.gate(command))
        self.body_mock.assert_called_once()

    def test_push_and_create_checks_only_the_body(self):
        self.body_mock.return_value = (False, "- Frontend review missing")
        reason = self.gate("git push -u origin HEAD && " + HEREDOC_CREATE)
        self.assertIn("Frontend review missing", reason)
        self.assertNotIn("CI checks", reason)

    def test_each_filtered_hook_checks_only_its_kind(self):
        command = HEREDOC_CREATE + " && gh issue create -t x --body y"
        self.body_mock.return_value = (False, "- Frontend review missing")
        pr = self.hooks.gate(command, REPO, "pr")
        self.assertIn("Frontend review missing", pr)
        self.assertNotIn("type label", pr)
        issue = self.hooks.gate(command, REPO, "issue")
        self.assertIn("type label", issue)
        self.assertNotIn("Frontend review", issue)

    def test_create_checks_only_the_body(self):
        # The test plan runs in GitHub CI (verification.yml), not here.
        self.assertFalse(hasattr(self.hooks, "_verify_plan"))
        self.assertIsNone(self.gate(HEREDOC_CREATE))
        self.body_mock.assert_called_once()

    def test_create_without_a_readable_body_is_blocked(self):
        self.assertIn("--body-file", self.gate("gh pr create --fill"))

    def test_editing_a_draft_skips_the_body(self):
        with mock.patch.object(self.hooks, "_is_draft", return_value=True):
            self.assertIsNone(self.gate("gh pr edit 5 --body 'wip'"))
        self.body_mock.assert_not_called()

    def test_ready_undo_is_not_gated(self):
        self.assertIsNone(self.gate("gh pr ready 5 --undo"))

    def test_issue_create_needs_a_type_label(self):
        reason = self.gate("gh issue create -t 'Thing' --body 'Fix the thing'")
        self.assertIn("type label", reason)
        self.assertIsNone(
            self.gate("gh issue create -t 'Thing' -l bug --body 'Broken'")
        )

    def test_issue_create_significant_feature_needs_a_design(self):
        reason = self.gate(
            "gh issue create -t 'New page' --label feature --body 'Build it'"
        )
        self.assertIn("design", reason)
        body = "### Size\n\nSmall: a change inside an existing page"
        command = (
            "gh issue create -t x --label 'feature,user-feedback' "
            f"--body \"$(cat <<'EOF'\n{body}\nEOF\n)\""
        )
        self.assertIsNone(self.gate(command))

    def test_issue_create_in_the_browser_is_not_gated(self):
        self.assertIsNone(self.gate("gh issue create --web"))

    def test_issue_labels(self):
        self.assertEqual(
            self.hooks.issue_labels(
                'gh issue create -l bug --label "feature, user-feedback"'
            ),
            ["bug", "feature", "user-feedback"],
        )

    def test_draft_skips_the_body(self):
        self.assertIsNone(self.gate("gh pr create --draft --fill"))
        self.body_mock.assert_not_called()


class DesignCheckTest(unittest.TestCase):
    """post-edit runs the frontend convention rules on a website file."""

    def setUp(self):
        self.hooks = _load("agent_hooks")
        self.repo = Path(tempfile.mkdtemp()).resolve()
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts" / "ci_local.py").write_text("")
        self.bin = self.repo / "frontend/app/node_modules/.bin"
        self.bin.mkdir(parents=True)
        (self.bin / "jiti").write_text("")
        self.source = self.repo / "frontend/app/src/components/X.astro"
        self.source.parent.mkdir(parents=True)
        self.source.write_text("<div />")

    def run_check(self, rel, returncode=1, stdout="hex_colour: why\n  x"):
        done = mock.Mock(returncode=returncode, stdout=stdout)
        with mock.patch.object(
            self.hooks.subprocess, "run", return_value=done
        ) as run:
            found = self.hooks.design_check(self.repo, rel)
        return found, run

    def test_reports_broken_rules(self):
        found, run = self.run_check("frontend/app/src/components/X.astro")
        self.assertIn("hex_colour: why", found)
        self.assertIn(
            "testing/conventions/check_files.ts", run.call_args.args[0]
        )

    def test_quiet_when_the_file_passes_or_node_fails(self):
        rel = "frontend/app/src/components/X.astro"
        self.assertIsNone(self.run_check(rel, returncode=0, stdout="")[0])
        self.assertIsNone(self.run_check(rel, returncode=2, stdout="boom")[0])

    def test_skips_files_the_rules_do_not_scan(self):
        for rel in ("frontend/app/README.md", "frontend/app/testing/x.ts"):
            found, run = self.run_check(rel)
            self.assertIsNone(found)
            run.assert_not_called()

    def test_skips_without_node_modules(self):
        (self.bin / "jiti").unlink()
        found, run = self.run_check("frontend/app/src/components/X.astro")
        self.assertIsNone(found)
        run.assert_not_called()

    def test_post_edit_blocks_on_a_website_file(self):
        with mock.patch.object(
            self.hooks, "_repo", return_value=self.repo
        ), mock.patch.object(
            self.hooks, "design_check", return_value="hex_colour: why"
        ) as check:
            message, act = self.hooks.post_edit(str(self.source))
        self.assertEqual((message, act), ("hex_colour: why", True))
        check.assert_called_once_with(
            self.repo, "frontend/app/src/components/X.astro"
        )


class ClientOutputTest(unittest.TestCase):
    def run_main(self, client, event, data):
        hooks = _load("agent_hooks")
        with mock.patch.object(
            hooks, "gate", return_value="blocked because"
        ), mock.patch("sys.stdin") as stdin, mock.patch(
            "sys.stdout"
        ) as stdout, mock.patch(
            "sys.stderr"
        ) as stderr:
            stdin.read.return_value = json.dumps(data)
            code = hooks.main(["agent_hooks.py", client, event])
        out = "".join(c.args[0] for c in stdout.write.call_args_list)
        err = "".join(c.args[0] for c in stderr.write.call_args_list)
        return code, out, err

    def test_claude_blocks_with_exit_2(self):
        code, _, err = self.run_main(
            "claude",
            "pre-shell",
            {"tool_input": {"command": "gh pr create --fill"}},
        )
        self.assertEqual(code, 2)
        self.assertIn("blocked because", err)

    def test_cursor_denies_with_json(self):
        code, out, _ = self.run_main(
            "cursor", "pre-shell", {"command": "gh pr create --fill"}
        )
        self.assertEqual(code, 0)
        reply = json.loads(out)
        self.assertEqual(reply["permission"], "deny")
        self.assertIn("blocked because", reply["agent_message"])


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class SessionStartTest(unittest.TestCase):
    """The session-start preflight: Node, native modules, backend venv."""

    def setUp(self):
        self.hooks = _load("agent_hooks")

    def preflight(self, on_path, better, stale=(), venv_missing=False):
        hooks = self.hooks
        # The module agent_hooks imports (it puts scripts/ on sys.path).
        ci_local = importlib.import_module("ci_local")

        with mock.patch.dict(
            "os.environ", {"PATH": "/usr/bin"}
        ), mock.patch.object(
            ci_local, "_node_major", return_value=on_path
        ), mock.patch.object(
            ci_local, "node_path", return_value=better
        ), mock.patch.object(
            hooks, "_stale_native", return_value=list(stale)
        ), mock.patch.object(
            hooks, "_backend_venv_missing", return_value=venv_missing
        ):
            return hooks.preflight(REPO)

    def test_an_old_node_puts_nvms_node_22_first(self):
        notes, env = self.preflight(12, "/nvm/v22/bin:/usr/bin")
        self.assertEqual(env, {"PATH": "/nvm/v22/bin"})
        self.assertIn("v12", notes[0])
        self.assertIn("/nvm/v22/bin is now first on PATH", notes[0])

    def test_an_old_node_with_no_node_22_says_how_to_install_it(self):
        # No addon check under the old Node: every addon would look stale.
        notes, env = self.preflight(12, "/usr/bin", stale=["better-sqlite3"])
        self.assertEqual(env, {})
        self.assertEqual(len(notes), 1)
        self.assertIn("nvm install 22", notes[0])

    def test_silent_when_the_environment_is_ready(self):
        self.assertEqual(self.preflight(22, "/usr/bin"), ([], {}))

    def test_reports_stale_native_modules_and_a_missing_venv(self):
        notes, _ = self.preflight(
            22, "/usr/bin", stale=["better-sqlite3"], venv_missing=True
        )
        self.assertIn("npm rebuild better-sqlite3", notes[0])
        self.assertIn("pipenv sync --dev", notes[1])

    def test_claude_writes_path_to_the_env_file(self):
        hooks = self.hooks
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / "env.sh"
            with mock.patch.object(
                hooks,
                "preflight",
                return_value=(["node was v12"], {"PATH": "/nvm/v22/bin"}),
            ), mock.patch.dict(
                "os.environ", {"CLAUDE_ENV_FILE": str(env_file)}
            ):
                reply = json.loads(hooks.session_start("claude", REPO))
            self.assertEqual(
                env_file.read_text(), 'export PATH=/nvm/v22/bin:"$PATH"\n'
            )
        context = reply["hookSpecificOutput"]["additionalContext"]
        self.assertIn("node was v12", context)

    def test_cursor_returns_the_path_and_nothing_when_ready(self):
        hooks = self.hooks
        with mock.patch.object(
            hooks,
            "preflight",
            return_value=(["node was v12"], {"PATH": "/nvm/v22/bin"}),
        ), mock.patch.dict("os.environ", {"PATH": "/usr/bin"}):
            reply = json.loads(hooks.session_start("cursor", REPO))
        self.assertEqual(reply["env"]["PATH"], "/nvm/v22/bin:/usr/bin")
        with mock.patch.object(hooks, "preflight", return_value=([], {})):
            self.assertIsNone(hooks.session_start("claude", REPO))

    def test_a_linked_uv_venv_counts_as_the_backend_venv(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "backend" / ".venv" / "bin").mkdir(parents=True)
            (repo / "backend" / "Pipfile").write_text("")
            (repo / "backend" / ".venv" / "bin" / "python").write_text("")
            with mock.patch("shutil.which", return_value=None):
                missing = self.hooks._backend_venv_missing(  # pylint: disable=protected-access
                    repo
                )
            self.assertFalse(missing)
            (repo / "backend" / ".venv" / "bin" / "python").unlink()
            with mock.patch("shutil.which", return_value=None):
                missing = self.hooks._backend_venv_missing(  # pylint: disable=protected-access
                    repo
                )
            self.assertTrue(missing)

    def test_native_addons_are_found_by_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            modules = Path(tmp)
            for rel in (
                "better-sqlite3/build/Release/better_sqlite3.node",
                "@scope/pkg/build/Release/addon.node",
                "plain/index.js",
            ):
                (modules / rel).parent.mkdir(parents=True, exist_ok=True)
                (modules / rel).write_text("")
            found = (
                self.hooks._native_addons(  # pylint: disable=protected-access
                    modules
                )
            )
        self.assertEqual(
            sorted(found.values()), ["@scope/pkg", "better-sqlite3"]
        )


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class CiLocalPlanTest(unittest.TestCase):
    def setUp(self):
        self.ci = _load("ci_local")

    def names(self, changed):
        return [c.name for c in self.ci.plan(changed, False, False, {})]

    def test_checks_follow_the_changed_paths(self):
        self.assertEqual(
            self.names(["backend/fleets/models.py"]),
            ["backend-lint", "backend-tests"],
        )
        self.assertEqual(
            self.names(["frontend/app/src/pages/index.astro"]),
            ["frontend-tests", "frontend-types"],
        )
        self.assertEqual(
            self.names(["desktop/src/main/api.js"]),
            [
                "backend-tests",
                "desktop",
            ],
        )
        self.assertEqual(self.names(["bot/main.py"]), ["bot"])
        self.assertEqual(
            self.names([".claude/rules/testing.md"]),
            ["agent-config", "backend-tests"],
        )

    def test_docs_run_only_the_app_tests(self):
        (check,) = self.ci.plan(["docs/README.md"], False, False, {})
        self.assertIn("app.tests", check.steps[-1])

    def test_migrations_add_the_migration_tests(self):
        (tests,) = self.ci.plan(
            ["backend/fleets/migrations/0099_x.py"], False, False, {}
        )
        self.assertIn("migration", tests.steps[-1])
        self.assertIn("--tag", tests.steps[-1])

    def test_story_and_component_changes_play_the_stories(self):
        self.assertIn(
            "rust-browser",
            self.names(["frontend/app/rust/stories/eve/fit.stories.ts"]),
        )
        self.assertIn(
            "rust-browser",
            self.names(["frontend/app/src/components/blocks/Card.astro"]),
        )
        self.assertNotIn(
            "rust-browser", self.names(["frontend/app/src/pages/index.astro"])
        )

    def test_unrelated_changes_run_nothing(self):
        self.assertEqual(self.names(["mobile/App.tsx"]), [])

    def backend_step(self, changed, **kwargs):
        checks = self.ci.plan(changed, False, False, {}, **kwargs)
        (tests,) = [c for c in checks if c.name == "backend-tests"]
        return tests, next(s for s in tests.steps if "--parallel" in s)

    def test_an_app_change_tests_that_app_and_its_importers(self):
        tests, step = self.backend_step(["backend/moons/models.py"])
        self.assertIn("moons", step)
        self.assertIn("app", step)
        self.assertNotIn("fleets", step)
        self.assertTrue(tests.cache_key.startswith("backend-tests:"))

    def test_a_module_is_matched_not_its_whole_app(self):
        apps = self.ci.affected_backend_apps(["backend/eveonline/scopes.py"])
        self.assertIn("tribes", apps)  # tribes imports eveonline.scopes
        self.assertNotIn("moons", apps)

    def test_shared_files_and_the_flag_run_the_whole_suite(self):
        for changed, kwargs in (
            (["backend/app/settings_test.py"], {}),
            (["backend/Pipfile.lock"], {}),
            (["backend/moons/models.py"], {"full_backend": True}),
        ):
            tests, step = self.backend_step(changed, **kwargs)
            self.assertEqual("--exclude-tag", step[-2])
            self.assertEqual("backend-tests", tests.cache_key)

    def test_tests_run_on_a_copy_of_the_template(self):
        tests, _ = self.backend_step(["backend/moons/models.py"])
        self.assertIn(
            ["cp", self.ci.TEMPLATE_DB, self.ci.TEST_DB], tests.steps
        )
        # The parallel clones from the last run are removed first.
        self.assertLess(
            tests.steps.index(["rm", "-rf", ".test-db/run"]),
            tests.steps.index(["cp", self.ci.TEMPLATE_DB, self.ci.TEST_DB]),
        )
        self.assertEqual(self.ci.TEST_DB, tests.env["TEST_DB_NAME"])
        self.assertNotEqual(self.ci.TEMPLATE_DB, self.ci.TEST_DB)

    def test_text_only_website_changes_skip_the_type_check(self):
        with mock.patch.object(
            self.ci, "removed_translation_keys", return_value=[]
        ):
            self.assertEqual(
                self.names(["frontend/app/src/i18n/ui.ts"]),
                ["frontend-tests"],
            )
            self.assertNotIn(
                "frontend-types", self.names(["frontend/app/README.md"])
            )
        with mock.patch.object(
            self.ci, "removed_translation_keys", return_value=["gone"]
        ):
            self.assertIn(
                "frontend-types", self.names(["frontend/app/src/i18n/ui.ts"])
            )


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class CursorHooksTest(unittest.TestCase):
    def test_every_claude_hook_has_a_cursor_event(self):
        sync = _load("sync_agent_config")
        settings = (REPO / ".claude" / "settings.json").read_text()
        cursor = json.loads(sync.render_hooks(settings))
        self.assertEqual(
            set(cursor["hooks"]),
            {
                "beforeShellExecution",
                "postToolUse",
                "beforeSubmitPrompt",
                "sessionStart",
            },
        )
        for entries in cursor["hooks"].values():
            for entry in entries:
                self.assertIn(" cursor ", entry["command"])
                self.assertNotIn("CLAUDE_PROJECT_DIR", entry["command"])
        # The kinds Claude filters with `if` are one unfiltered Cursor hook.
        self.assertEqual(
            cursor["hooks"]["beforeShellExecution"],
            [
                {
                    "command": "python3 scripts/agent_hooks.py cursor pre-shell",
                    "timeout": 120,
                }
            ],
        )

    def test_claude_shell_hooks_are_filtered(self):
        settings = json.loads((REPO / ".claude" / "settings.json").read_text())
        (group,) = settings["hooks"]["PreToolUse"]
        for hook in group["hooks"]:
            self.assertTrue(hook["if"].startswith("Bash("), hook)
            self.assertIn(hook["command"].rsplit(" ", 1)[1], ("pr", "issue"))


PARALLEL_FAILURE = """Preserving test database for alias 'default'...
noise from a signal

test_x (fleets.tests.test_views.FleetTest) failed:

    AssertionError('1 != 2')

Unfortunately, tracebacks cannot be pickled, making it impossible for the
parallel test runner to handle this exception cleanly.
Ran 10 tests in 1.0s
FAILED (failures=1)
"""


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class DjangoExcerptTest(unittest.TestCase):
    def test_parallel_failure_shows_the_test_not_the_noise(self):
        excerpt = _load("ci_local").django_excerpt(PARALLEL_FAILURE)
        self.assertIn("FleetTest) failed:", excerpt)
        self.assertIn("1 != 2", excerpt)
        self.assertIn("FAILED (failures=1)", excerpt)
        self.assertNotIn("noise from a signal", excerpt)
        self.assertNotIn("Unfortunately", excerpt)
