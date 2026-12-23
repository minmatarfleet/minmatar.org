"""The verification scripts: the pull request's test plan
(scripts/test_plan.py, its rules in check_pull_request.py, the runs in
verify_test_plan.py), changed-line coverage (check_diff_coverage.py) and how
ci_local.py runs them.

They read the repo checkout, so they skip when only `backend/` is present
(the backend Docker image).
"""

import contextlib
import fcntl
import hashlib
import importlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
SCRIPTS = REPO / "scripts"
TEMPLATE = REPO / ".github" / "pull_request_template.md"
HAS_REPO = (SCRIPTS / "verify_test_plan.py").exists() and TEMPLATE.exists()


def _load(name):
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    # dataclasses look their module up in sys.modules.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


TESTS_PY = """
class RosterTests(TestCase):
    def test_fc_sees_hidden(self):
        pass
"""
VITEST = """
describe('roster', () => {
    it('shows the empty state', () => {})
})
"""
FILES = {
    "backend/fleets/tests/test_roster.py": TESTS_PY,
    "frontend/app/testing/pages/roster.test.ts": VITEST,
}


def _read(path):
    return FILES.get(path)


def plan_body(rows, box="Changes behaviour or fixes a bug", reason=""):
    """The real template with the test plan filled in, and every other
    section answered."""
    text = TEMPLATE.read_text(encoding="utf-8")
    for phrase in (
        "No issue for this change",
        "No website changes",
        "No changes under frontend/app/src/",
        "No backend changes",
        "No shared component or token changed",
        "No documented behaviour changed",
        box,
    ):
        text = text.replace(f"- [ ] {phrase}", f"- [x] {phrase}", 1)
    text = text.replace("Issue:", "Issue: tooling, no issue", 1)
    table = "\n".join(f"| {behaviour} | {test} |" for behaviour, test in rows)
    text = text.replace("|  |  |", table or "|  |  |", 1)
    text = text.replace(
        "Why no behaviour changed:", f"Why no behaviour changed: {reason}", 1
    )
    return text


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class TestPlanParseTest(unittest.TestCase):
    def setUp(self):
        self.plan = _load("test_plan")

    def parse(self, cell):
        return self.plan.parse(cell, exists=lambda path: path in FILES)

    def test_django_label_resolves_to_its_file(self):
        ref = self.parse(
            "`fleets.tests.test_roster.RosterTests.test_fc_sees_hidden`"
        )
        self.assertEqual(ref.kind, "django")
        self.assertEqual(ref.path, "backend/fleets/tests/test_roster.py")
        self.assertEqual(ref.name, "RosterTests.test_fc_sees_hidden")
        self.assertEqual(
            ref.label,
            "fleets.tests.test_roster.RosterTests.test_fc_sees_hidden",
        )

    def test_python_path_form(self):
        ref = self.parse("bot/tests/test_timer.py::TimerTests::test_off_loop")
        self.assertEqual(ref.kind, "unittest")
        self.assertEqual(
            ref.label, "tests.test_timer.TimerTests.test_off_loop"
        )
        self.assertEqual(ref.project, "bot")
        ref = self.parse(
            "backend/fleets/tests/test_roster.py::RosterTests::test_x"
        )
        self.assertEqual(ref.kind, "django")
        self.assertEqual(
            ref.label, "fleets.tests.test_roster.RosterTests.test_x"
        )

    def test_js_forms_pick_their_runner(self):
        cases = {
            "frontend/app/testing/pages/roster.test.ts > roster > shows": "vitest",
            "frontend/app/testing/e2e/specs/smoke.e2e.mjs > GET / as member": "e2e",
            "desktop/test/intel.test.js > parses local": "node",
        }
        for cell, kind in cases.items():
            self.assertEqual(self.parse(cell).kind, kind, cell)

    def test_manual_rows(self):
        ref = self.parse("manual: checked in the EVE client at 1080p")
        self.assertFalse(ref.automated)
        self.assertEqual(ref.note, "checked in the EVE client at 1080p")

    def test_unreadable_names_say_why(self):
        for cell in (
            "",
            "the roster test",
            "bot/x.py::OnlyClass",
            "README.md > x",
        ):
            self.assertIsInstance(self.parse(cell), str, cell)
        self.assertIn(
            "no module", self.parse("nothere.tests.test_x.Class.test_y")
        )

    def test_rows_skip_the_header_and_the_empty_template_row(self):
        section = (
            "| Behaviour or edge case | Test |\n| --- | --- |\n|  |  |\n"
            "| empty roster | `a.b.c.D.e` |\n"
        )
        self.assertEqual(
            self.plan.rows(section), [("empty roster", "`a.b.c.D.e`")]
        )

    def test_exists_reads_python_and_js(self):
        plan = self.plan
        ok = self.parse(
            "fleets.tests.test_roster.RosterTests.test_fc_sees_hidden"
        )
        self.assertTrue(plan.exists(ok, _read))
        missing = self.parse("fleets.tests.test_roster.RosterTests.test_nope")
        self.assertFalse(plan.exists(missing, _read))
        js = self.parse(
            "frontend/app/testing/pages/roster.test.ts > roster > shows the empty state"
        )
        self.assertTrue(plan.exists(js, _read))
        js = self.parse(
            "frontend/app/testing/pages/roster.test.ts > roster > nope"
        )
        self.assertFalse(plan.exists(js, _read))
        e2e = self.parse(
            "frontend/app/testing/e2e/specs/smoke.e2e.mjs > GET / as member"
        )
        self.assertIsNone(plan.exists(e2e, _read, None))
        self.assertTrue(plan.exists(e2e, _read, {e2e.cited}))

    def test_titles_with_apostrophes_match(self):
        plan = self.plan
        escaped = "it('doesn\\'t list a pilot who leads nothing', () => {})"
        self.assertTrue(
            plan.js_test_exists(
                escaped, "doesn't list a pilot who leads nothing"
            )
        )
        double = 'it("doesn\'t list a pilot", () => {})'
        self.assertTrue(
            plan.js_test_exists(double, "doesn\u2019t list a pilot")
        )
        self.assertFalse(plan.js_test_exists(double, "lists a pilot"))
        e2e = self.parse(
            "frontend/app/testing/e2e/specs/tribes.e2e.mjs > chief\u2019s roster"
        )
        self.assertTrue(
            plan.exists(
                e2e,
                _read,
                {
                    "frontend/app/testing/e2e/specs/tribes.e2e.mjs > chief's roster"
                },
            )
        )

    def test_e2e_names_lists_the_real_specs(self):
        names = self.plan.e2e_names(REPO)
        if names is None:
            self.skipTest("node isn't installed")
        self.assertIn(
            "frontend/app/testing/e2e/specs/smoke.e2e.mjs > GET / as anonymous",
            names,
        )


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class TestPlanCheckTest(unittest.TestCase):
    """The Test plan rules in check_pull_request.py."""

    def setUp(self):
        self.module = _load("check_pull_request")

    def errors(self, body, changed=(), added=(), e2e=None):
        found, _ = self.module.check(
            body,
            list(changed),
            [],
            {},
            new_files=list(added),
            read=_read,
            e2e=e2e,
        )
        return [e for e in found if e.startswith("Test plan")]

    def test_one_box(self):
        text = plan_body([], box="nothing")
        self.assertIn("tick exactly one", self.errors(text)[0])

    def test_no_behaviour_change_needs_a_reason(self):
        self.assertTrue(self.errors(plan_body([], box="No behaviour changed")))
        self.assertEqual(
            self.errors(
                plan_body([], box="No behaviour changed", reason="rename only")
            ),
            [],
        )

    def test_a_new_page_or_endpoint_is_a_behaviour_change(self):
        text = plan_body([], box="No behaviour changed", reason="rename only")
        for added in (
            "frontend/app/src/pages/fleets/new.astro",
            "backend/fleets/endpoints/get_fleet_roster.py",
        ):
            errors = self.errors(text, changed=[added], added=[added])
            self.assertTrue(any("new behaviour" in e for e in errors), added)

    def test_behaviour_change_needs_rows(self):
        self.assertIn("list each behaviour", self.errors(plan_body([]))[0])

    def test_named_tests_must_exist_and_one_be_in_the_diff(self):
        good = "fleets.tests.test_roster.RosterTests.test_fc_sees_hidden"
        changed = ["backend/fleets/tests/test_roster.py"]
        self.assertEqual(
            self.errors(plan_body([("FC sees", good)]), changed), []
        )
        # Exists, but nothing this pull request touches.
        errors = self.errors(
            plan_body([("FC sees", good)]), ["backend/fleets/x.py"]
        )
        self.assertIn(
            "at least one test that this pull request adds", errors[0]
        )
        missing = "fleets.tests.test_roster.RosterTests.test_gone"
        errors = self.errors(plan_body([("FC sees", missing)]), changed)
        self.assertIn("doesn't exist", errors[0])

    def test_rows_need_a_behaviour_and_manual_rows_a_note(self):
        good = "fleets.tests.test_roster.RosterTests.test_fc_sees_hidden"
        changed = ["backend/fleets/tests/test_roster.py"]
        errors = self.errors(plan_body([("", good)]), changed)
        self.assertIn("say which behaviour", errors[0])
        errors = self.errors(
            plan_body([("FC sees", good), ("client", "manual: ok")]), changed
        )
        self.assertIn("manual row says what was checked", errors[0])

    def test_e2e_names_are_checked_when_node_lists_them(self):
        name = "frontend/app/testing/e2e/specs/fleets.e2e.mjs > member opens the live fleet"
        changed = ["frontend/app/testing/e2e/specs/fleets.e2e.mjs"]
        self.assertEqual(
            self.errors(plan_body([("opens", name)]), changed, e2e={name}), []
        )
        self.assertIn(
            "doesn't exist",
            self.errors(plan_body([("opens", name)]), changed, e2e=set())[0],
        )
        # Without node, the run still checks it; only a notice here.
        self.assertEqual(
            self.errors(plan_body([("opens", name)]), changed, e2e=None), []
        )


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class VerifyTestPlanTest(unittest.TestCase):
    def setUp(self):
        self.verify = _load("verify_test_plan")
        self.plan = _load("test_plan")

    def test_unittest_results_read_python_310_and_311(self):
        output = (
            "test_a (fleets.tests.test_x.XTests) ... ok\n"
            "test_b (fleets.tests.test_x.XTests.test_b) ... FAIL\n"
            "test_c (fleets.tests.test_x.XTests)\nDocstring line ... ERROR\n"
            "test_d (fleets.tests.test_x.XTests) ... skipped 'slow'\n"
            "test_e (fleets.tests.test_x.XTests) ... Disabling signals\n"
            "User 'AdminDude' (ID 1) created\n"
            "ok\n"
        )
        self.assertEqual(
            self.verify.unittest_results(output),
            {
                "fleets.tests.test_x.XTests.test_a": "passed",
                "fleets.tests.test_x.XTests.test_b": "failed",
                "fleets.tests.test_x.XTests.test_c": "failed",
                "fleets.tests.test_x.XTests.test_d": "skipped",
                "fleets.tests.test_x.XTests.test_e": "passed",
            },
        )

    def test_tap_results_nest_describe_blocks(self):
        output = (
            "# Subtest: intel\n"
            "    # Subtest: parses local\n"
            "    ok 1 - parses local\n"
            "    not ok 2 - parses dscan\n"
            "ok 1 - intel\n"
            "not ok 2 - flat test\n"
        )
        found = self.verify.tap_results(output)
        self.assertEqual(found["intel > parses local"], "passed")
        self.assertEqual(found["intel > parses dscan"], "failed")
        self.assertEqual(found["flat test"], "failed")

    def test_vitest_results_match_a_typographic_apostrophe(self):
        report = {
            "testResults": [
                {
                    "name": str(REPO / "frontend/app/testing/x.test.ts"),
                    "assertionResults": [
                        {
                            "ancestorTitles": ["roster"],
                            "title": "doesn't list",
                            "status": "passed",
                        }
                    ],
                }
            ]
        }
        found = self.verify.vitest_results(report, REPO)
        cited = self.plan.straight("roster > doesn\u2019t list")
        self.assertEqual(
            found[("frontend/app/testing/x.test.ts", cited)], "passed"
        )

    def test_vitest_results_match_title_or_full_path(self):
        report = {
            "testResults": [
                {
                    "name": str(REPO / "frontend/app/testing/x.test.ts"),
                    "assertionResults": [
                        {
                            "ancestorTitles": ["roster"],
                            "title": "empty",
                            "status": "failed",
                        }
                    ],
                }
            ]
        }
        found = self.verify.vitest_results(report, REPO)
        self.assertEqual(
            found[("frontend/app/testing/x.test.ts", "roster > empty")],
            "failed",
        )
        self.assertEqual(
            found[("frontend/app/testing/x.test.ts", "empty")], "failed"
        )

    def _refs(self, *names):
        return [
            self.plan.TestRef(
                f"a.tests.test_x.T.{n}",
                "django",
                "backend/a/tests/test_x.py",
                f"T.{n}",
            )
            for n in names
        ]

    def test_every_named_test_must_pass_here(self):
        refs = self._refs("test_a", "test_b", "test_c")
        head = {
            refs[0].cited: "passed",
            refs[1].cited: "failed",
            refs[2].cited: "skipped",
        }
        errors, _ = self.verify.verify(refs, head, None, set(), True)
        self.assertEqual(len(errors), 2)
        self.assertIn("fails on this branch", errors[0])
        self.assertIn("is skipped on this branch", errors[1])

    def test_an_e2e_test_skipped_for_the_sde_is_a_notice(self):
        ref = self.plan.TestRef(
            "frontend/app/testing/e2e/specs/x.e2e.mjs > t",
            "e2e",
            "frontend/app/testing/e2e/specs/x.e2e.mjs",
            "t",
        )
        errors, notices = self.verify.verify(
            [ref], {ref.cited: "skipped"}, None, set(), True
        )
        self.assertEqual(errors, [])
        self.assertIn("SDE", notices[0])

    def test_a_new_test_must_fail_on_the_base_branch(self):
        refs = self._refs("test_a")
        head = {refs[0].cited: "passed"}
        changed = {"backend/a/tests/test_x.py"}
        for base_status in ("passed", "skipped"):
            errors, _ = self.verify.verify(
                refs, head, {refs[0].cited: base_status}, changed, True
            )
            self.assertIn("fails on the base branch", errors[0], base_status)
        for base_status in ("failed", "missing"):
            errors, _ = self.verify.verify(
                refs, head, {refs[0].cited: base_status}, changed, True
            )
            self.assertEqual(errors, [], base_status)

    def test_an_existing_test_is_no_evidence(self):
        refs = self._refs("test_a")
        errors, _ = self.verify.verify(
            refs,
            {refs[0].cited: "passed"},
            {refs[0].cited: "failed"},
            set(),
            True,
        )
        self.assertIn("No named test is in a file", errors[0])

    def test_overlay_takes_test_files_only(self):
        pattern = self.verify.TEST_SUPPORT
        for path in (
            "backend/fleets/tests/test_x.py",
            "backend/app/test.py",
            "frontend/app/testing/pages/x.test.ts",
            "frontend/app/testing/e2e/specs/x.e2e.mjs",
            "desktop/test/intel.test.js",
        ):
            self.assertTrue(pattern.search(path), path)
        for path in (
            "backend/fleets/router.py",
            "frontend/app/src/pages/x.astro",
        ):
            self.assertFalse(pattern.search(path), path)

    def test_needs_run(self):
        good = plan_body([("x", "a.tests.test_x.T.test_a")])
        with mock.patch("builtins.print") as printed:
            self.verify.needs_run(good)
        printed.assert_called_with("run=true")
        with mock.patch("builtins.print") as printed:
            self.verify.needs_run(
                plan_body([], box="No behaviour changed", reason="docs")
            )
        printed.assert_called_with("run=false")

    def test_the_second_side_waits_for_the_first_install(self):
        """CI runs both sides at once in one checkout: a side that starts
        while the other installs must not run on half of node_modules."""
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        app = tmp / "frontend/app"
        app.mkdir(parents=True)
        installs, installing = [], threading.Event()
        second_done = threading.Event()

        def fake_run(cmd, cwd, env=None, timeout=3600):
            installs.append(cmd[0])
            (app / "node_modules").mkdir()
            installing.set()
            # Without the lock the second side finishes during the install.
            second_done.wait(0.5)
            (app / "node_modules" / "complete").touch()

        seen = []

        def second_side():
            installing.wait(5)
            self.verify.Runner(tmp, tmp, "base").node_modules("frontend/app")
            seen.append((app / "node_modules" / "complete").exists())
            second_done.set()

        with (
            mock.patch.object(self.verify, "ROOT", tmp),
            mock.patch.object(self.verify, "_run", fake_run),
        ):
            other = threading.Thread(target=second_side)
            other.start()
            self.verify.Runner(tmp, tmp, "head").node_modules("frontend/app")
            other.join(10)
        self.assertEqual((installs, seen), (["npm"], [True]))

    def test_the_bot_venv_is_made_under_the_install_lock(self):
        """The other side must not import from a half-installed venv."""
        ref = mock.Mock(project="bot", label="tests.test_x.T.test_a")
        with tempfile.TemporaryDirectory() as tmp:
            runner = self.verify.Runner(Path(tmp), Path(tmp), "head")
            held = []

            def pipenv_bin(project):
                self.assertEqual(project, "bot")
                with open(
                    Path(tmp) / "install.lock", "w", encoding="utf-8"
                ) as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        held.append(False)
                    except BlockingIOError:
                        held.append(True)

            with (
                mock.patch.object(
                    self.verify.ci_local, "pipenv_bin", side_effect=pipenv_bin
                ),
                mock.patch.object(
                    self.verify, "_run", return_value=mock.Mock(stdout="")
                ),
            ):
                runner.unittest([ref])
        self.assertEqual(held, [True])


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class DiffCoverageTest(unittest.TestCase):
    def setUp(self):
        self.cov = _load("check_diff_coverage")

    def test_python_report_paths(self):
        report = {
            "files": {
                "fleets/router.py": {
                    "executed_lines": [1, 2],
                    "missing_lines": [3],
                },
                str(REPO / "backend/app/x.py"): {
                    "executed_lines": [5],
                    "missing_lines": [],
                },
            }
        }
        found = self.cov.python_lines(report)
        self.assertEqual(
            found["backend/fleets/router.py"], ({1, 2, 3}, {1, 2})
        )
        self.assertEqual(found["backend/app/x.py"], ({5}, {5}))

    def test_istanbul_report(self):
        report = {
            "x": {
                "path": str(REPO / "frontend/app/src/helpers/x.ts"),
                "statementMap": {
                    "0": {"start": {"line": 3}},
                    "1": {"start": {"line": 4}},
                },
                "s": {"0": 1, "1": 0},
            }
        }
        self.assertEqual(
            self.cov.istanbul_lines(report)["frontend/app/src/helpers/x.ts"],
            ({3, 4}, {3}),
        )

    def test_measure_counts_only_changed_executable_lines(self):
        changed = {"backend/fleets/router.py": {2, 3, 10}}
        coverage = {"backend/fleets/router.py": ({1, 2, 3}, {1, 2})}
        with mock.patch.object(Path, "exists", return_value=True):
            covered, total, missed, _ = self.cov.measure(
                changed, coverage, ("backend/*.py",), ()
            )
        self.assertEqual((covered, total), (1, 2))
        self.assertEqual(missed, {"backend/fleets/router.py": [3]})

    def test_a_module_no_test_imports_counts_as_not_run(self):
        changed = {"backend/fleets/orphan.py": {1, 2, 3}}
        with mock.patch.object(Path, "exists", return_value=True):
            covered, total, _, unreported = self.cov.measure(
                changed, {}, ("backend/*.py",), (), unrun=lambda path: {1, 3}
            )
        self.assertEqual((covered, total, unreported), (0, 2, []))

    def test_python_statements_skip_docstrings(self):
        source = '"""Doc."""\n\nimport os\n\n\ndef f():\n    """Doc."""\n    return 1\n'
        self.assertEqual(self.cov.python_statements(source), {3, 6, 8})

    def test_coveragerc_omits_apply(self):
        omit = self.cov.coveragerc_omit()
        self.assertIn("*/migrations/*", omit)
        self.assertIn("backend/eveonline/client.py", omit)

    def test_coveragerc_omits_only_the_root_manage_py(self):
        # Endpoint modules called manage.py (campaigns, learning, surveys)
        # are measured; only the Django entry point is left out.
        omit = self.cov.coveragerc_omit()
        self.assertIn("backend/manage.py", omit)
        self.assertNotIn("backend/./manage.py", omit)
        rc = (self.cov.ROOT / "backend/.coveragerc").read_text()
        self.assertNotIn("\n    manage.py\n", rc)

    def test_threshold(self):
        ok, lines = self.cov.report_area(
            "Backend", (7, 10, {"a.py": [1, 2, 3]}, []), 80, ""
        )
        self.assertFalse(ok)
        self.assertIn("7 of 10", lines[0])
        ok, _ = self.cov.report_area("Backend", (8, 10, {}, []), 80, "")
        self.assertTrue(ok)
        ok, lines = self.cov.report_area("Backend", (0, 0, {}, []), 80, "")
        self.assertTrue(ok)


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class CiLocalVerificationTest(unittest.TestCase):
    def setUp(self):
        self.ci = _load("ci_local")

    def names(self, changed, **kwargs):
        return {
            c.name: c
            for c in self.ci.plan(changed, False, False, {}, **kwargs)
        }

    def test_backend_tests_run_under_coverage_then_the_diff_check(self):
        check = self.names(["backend/fleets/router.py"])["backend-tests"]
        commands = [" ".join(step) for step in check.steps]
        self.assertTrue(any(" -m coverage run " in c for c in commands))
        self.assertTrue(
            any(
                "check_diff_coverage.py" in c and "--python" in c
                for c in commands
            )
        )

    def test_frontend_tests_measure_changed_lines(self):
        check = self.names(["frontend/app/src/helpers/x.ts"])["frontend-tests"]
        commands = [" ".join(step) for step in check.steps]
        self.assertTrue(any("--coverage.enabled" in c for c in commands))
        self.assertTrue(any("--istanbul" in c for c in commands))

    def test_test_plan_runs_with_a_description_and_code(self):
        with tempfile.NamedTemporaryFile(
            "w", suffix=".md", encoding="utf-8"
        ) as body:
            body.write("## Test plan\n")
            body.flush()
            checks = self.names(
                ["backend/fleets/router.py"], pr_body=body.name
            )
            self.assertIn("test-plan", checks)
            self.assertEqual(checks["test-plan"].before, "backend-tests")
            self.assertNotIn(
                "test-plan", self.names(["docs/x.md"], pr_body=body.name)
            )
        self.assertNotIn("test-plan", self.names(["backend/fleets/router.py"]))

    def test_e2e_only_when_asked(self):
        self.assertNotIn("e2e", self.names(["frontend/app/src/x.ts"]))
        self.assertIn("e2e", self.names(["frontend/app/src/x.ts"], e2e=True))

    def test_pr_body_file_saves_the_open_pull_requests(self):
        done = mock.Mock(
            returncode=0,
            stdout=json.dumps({"body": "## Test plan", "isDraft": False}),
        )
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            self.ci, "_state_dir", return_value=Path(tmp)
        ), mock.patch.object(
            self.ci.shutil, "which", return_value="/usr/bin/gh"
        ), mock.patch.object(
            self.ci.subprocess, "run", return_value=done
        ), mock.patch.dict(
            "os.environ", {"CI_LOCAL_NO_PR_BODY": ""}
        ):
            path = self.ci.pr_body_file(None)
            self.assertEqual(
                Path(path).read_text(encoding="utf-8"), "## Test plan"
            )
        done.stdout = json.dumps({"body": "x", "isDraft": True})
        with mock.patch.object(
            self.ci.shutil, "which", return_value="/usr/bin/gh"
        ), mock.patch.object(
            self.ci.subprocess, "run", return_value=done
        ), mock.patch.dict(
            "os.environ", {"CI_LOCAL_NO_PR_BODY": ""}
        ):
            self.assertIsNone(self.ci.pr_body_file(None))


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class CiLocalWorkerCapTest(unittest.TestCase):
    """Each test runner is capped so side-by-side checks fit in memory."""

    def setUp(self):
        self.ci = _load("ci_local")

    def test_default_is_a_quarter_of_the_cores_at_most_four(self):
        with mock.patch.dict("os.environ", {"CI_LOCAL_WORKERS": ""}):
            for cores, expected in (
                (24, "4"),
                (8, "2"),
                (2, "1"),
                (None, "1"),
            ):
                with mock.patch.object(
                    self.ci.os, "cpu_count", return_value=cores
                ):
                    self.assertEqual(self.ci.test_workers(), expected)

    def test_ci_local_workers_overrides_the_default(self):
        with mock.patch.dict("os.environ", {"CI_LOCAL_WORKERS": "2"}):
            self.assertEqual(self.ci.test_workers(), "2")
        with mock.patch.dict("os.environ", {"CI_LOCAL_WORKERS": "lots"}):
            with mock.patch.object(self.ci.os, "cpu_count", return_value=24):
                self.assertEqual(self.ci.test_workers(), "4")

    def test_runners_get_the_cap_unless_the_caller_set_one(self):
        check = self.ci.Check("x", ".", [["true"]], "why")
        seen = {}

        def fake_run(step, **kwargs):
            seen.update(kwargs["env"])
            return mock.Mock(returncode=0, stdout="")

        with tempfile.TemporaryDirectory() as logs, mock.patch.object(
            self.ci.subprocess, "run", side_effect=fake_run
        ), mock.patch.object(
            self.ci, "test_workers", return_value="3"
        ), mock.patch.object(
            self.ci, "node_path", return_value="/usr/bin"
        ):
            env = dict(self.ci.os.environ)
            env.pop("DJANGO_TEST_PROCESSES", None)
            env.pop("VITEST_MAX_WORKERS", None)
            with mock.patch.dict("os.environ", env, clear=True):
                self.ci.run_check(check, Path(logs))
            self.assertEqual(seen["DJANGO_TEST_PROCESSES"], "3")
            self.assertEqual(seen["VITEST_MAX_WORKERS"], "3")
            with mock.patch.dict(
                "os.environ", {**env, "VITEST_MAX_WORKERS": "1"}, clear=True
            ):
                self.ci.run_check(check, Path(logs))
            self.assertEqual(seen["VITEST_MAX_WORKERS"], "1")


@unittest.skipUnless(HAS_REPO, "needs the full repository checkout")
class FreshCheckoutTest(unittest.TestCase):
    """A new worktree runs the checks without hand setup: the test DB's
    folder, the backend venv and the errors when either can't be made."""

    def setUp(self):
        self.ci = _load("ci_local")
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / "backend").mkdir()
        (self.tmp / "backend" / "Pipfile").write_text(
            '[requires]\npython_version = "3.12"\n'
        )
        (self.tmp / "backend" / "Pipfile.lock").write_text(
            json.dumps(
                {
                    "default": {
                        "django": {
                            "version": "==5.2.1",
                            "markers": "python_version >= '3.10'",
                            "hashes": ["sha256:aa", "sha256:bb"],
                        },
                        "celery": {"version": "==5.4.0", "extras": ["redis"]},
                        "django-admin-tabs": {
                            "git": "https://github.com/x/tabs.git",
                            "ref": "441780aa",
                        },
                    },
                    "develop": {"black": {"version": "==24.1.0"}},
                }
            )
        )
        self.venvs = self.tmp / "venvs"
        patches = (
            mock.patch.object(self.ci, "ROOT", self.tmp),
            mock.patch.dict("os.environ", {"CI_LOCAL_VENVS": str(self.venvs)}),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def fake_uv(self, fail_install=False, on_venv=None):
        """subprocess.run for pipenv (no Python 3.12) and uv. ``on_venv``
        runs after `uv venv`, to stage another checkout's state."""
        calls = []

        def run(cmd, **kwargs):
            calls.append(cmd)
            if cmd[0] == "pipenv":
                return mock.Mock(
                    returncode=1,
                    stdout=b"" if cmd[1] == "--venv" else "",
                    stderr=(
                        b"No virtualenv"
                        if cmd[1] == "--venv"
                        else "Warning: Python 3.12 was not found on your "
                        "system...\n$ pipenv --python path/to/python\n"
                    ),
                )
            if cmd[:2] == ["uv", "venv"]:
                work = Path(cmd[-1])
                (work / "bin").mkdir(parents=True)
                (work / "bin" / "python").write_text("")
                if on_venv:
                    on_venv(work)
                return mock.Mock(returncode=0, stdout="", stderr="")
            requirements = Path(cmd[cmd.index("-r") + 1])
            calls.append(requirements.name)
            calls.append(requirements.read_text(encoding="utf-8"))
            if fail_install:
                return mock.Mock(
                    returncode=2,
                    stdout="",
                    stderr="  Building mysqlclient\nerror: mysql_config not found\n",
                )
            return mock.Mock(returncode=0, stdout="", stderr="")

        return calls, run

    def pipenv_bin(self, run):
        out = io.StringIO()
        with mock.patch.object(
            self.ci.shutil, "which", return_value="/usr/bin/x"
        ), mock.patch.object(
            self.ci.subprocess, "run", side_effect=run
        ), contextlib.redirect_stdout(
            out
        ):
            found = self.ci.pipenv_bin("backend")
        return found, out.getvalue()

    def test_lock_requirements_keep_pins_extras_markers_and_git(self):
        lock = json.loads((self.tmp / "backend" / "Pipfile.lock").read_text())

        self.assertEqual(
            self.ci.lock_requirements(lock, self.tmp / "backend"),
            (
                [
                    "celery[redis]==5.4.0",
                    "django==5.2.1 ; python_version >= '3.10'"
                    " --hash=sha256:aa --hash=sha256:bb",
                    "black==24.1.0",
                ],
                [
                    "django-admin-tabs @ "
                    "git+https://github.com/x/tabs.git@441780aa"
                ],
            ),
        )

    def test_lock_requirements_install_a_folder_of_the_repository(self):
        lock = {"default": {"python-jose": {"path": "./vendor/python-jose"}}}
        folder = (self.tmp / "backend" / "vendor" / "python-jose").resolve()

        self.assertEqual(
            self.ci.lock_requirements(lock, self.tmp / "backend"),
            ([], [f"python-jose @ {folder.as_uri()}"]),
        )

    def test_no_python_for_pipenv_builds_a_shared_uv_venv(self):
        calls, run = self.fake_uv()

        found, out = self.pipenv_bin(run)

        target = next(self.venvs.glob("backend-py3.12-*"))
        self.assertEqual(found, target / "bin")
        self.assertEqual(
            (self.tmp / "backend" / ".venv").resolve(), target.resolve()
        )
        self.assertIn(
            "pipenv sync failed in backend/: Warning: Python 3.12 was not "
            "found",
            out,
        )
        self.assertIn(
            ["uv", "venv", "--quiet", "--relocatable", "--python", "3.12"],
            [c[:6] for c in calls if isinstance(c, list)],
        )
        installs = [c for c in calls if isinstance(c, list) and c[1] == "pip"]
        # Pinned packages with the lock's hashes, then git without any.
        self.assertIn("--require-hashes", installs[0])
        self.assertNotIn("--require-hashes", installs[1])
        texts = [c for c in calls if isinstance(c, str)]
        self.assertIn("--hash=sha256:aa", texts[1])
        self.assertIn("git+https://github.com/x/tabs.git", texts[3])
        # Each build's files carry its process id: no two builds share one.
        self.assertTrue(all(f".{os.getpid()}." in n for n in texts[0::2]))
        self.assertEqual([], list(self.venvs.glob(".backend-*")))

    def test_a_second_checkout_reuses_the_venv(self):
        _, run = self.fake_uv()
        first, _ = self.pipenv_bin(run)
        (self.tmp / "backend" / ".venv").unlink()
        calls, run = self.fake_uv()

        second, _ = self.pipenv_bin(run)

        self.assertEqual(first, second)
        self.assertFalse([c for c in calls if c[0] == "uv"])
        self.assertTrue((self.tmp / "backend" / ".venv").is_symlink())

    def test_a_failed_build_says_why_and_leaves_nothing(self):
        _, run = self.fake_uv(fail_install=True)

        found, out = self.pipenv_bin(run)

        self.assertIsNone(found)
        self.assertIn("uv pip failed: error: mysql_config not found", out)
        self.assertEqual([], list(self.venvs.iterdir()))
        self.assertFalse((self.tmp / "backend" / ".venv").exists())

    def target(self):
        lock = (self.tmp / "backend" / "Pipfile.lock").read_bytes()
        digest = hashlib.sha256(lock).hexdigest()[:12]
        return self.venvs / f"backend-py3.12-{digest}"

    def test_a_half_deleted_venv_is_rebuilt(self):
        (self.target() / "lib").mkdir(parents=True)
        _, run = self.fake_uv()

        found, _ = self.pipenv_bin(run)

        self.assertEqual(found, self.target() / "bin")
        self.assertTrue((self.target() / "bin" / "python").exists())

    def test_another_checkout_finishing_first_wins(self):
        def finish_first(work):  # pylint: disable=unused-argument
            (self.target() / "bin").mkdir(parents=True)
            (self.target() / "bin" / "python").write_text("theirs")

        _, run = self.fake_uv(on_venv=finish_first)

        found, _ = self.pipenv_bin(run)

        self.assertEqual(found, self.target() / "bin")
        self.assertEqual(
            "theirs", (self.target() / "bin" / "python").read_text()
        )
        self.assertEqual([], list(self.venvs.glob(".backend-*")))

    def test_a_build_that_cant_land_says_why_in_one_line(self):
        def block(work):  # pylint: disable=unused-argument
            (self.target() / "junk").mkdir(parents=True)

        _, run = self.fake_uv(on_venv=block)

        found, out = self.pipenv_bin(run)

        self.assertIsNone(found)
        self.assertIn("ci_local: couldn't build the backend/ venv:", out)

    def test_a_real_venv_folder_is_left_alone(self):
        real = self.tmp / "backend" / ".venv"
        real.mkdir()
        _, run = self.fake_uv()

        self.pipenv_bin(run)

        self.assertTrue(real.is_dir())
        self.assertFalse(real.is_symlink())

    def test_migrate_creates_the_test_db_folder(self):
        ci_test_db = importlib.import_module("ci_test_db")
        db = self.tmp / "fresh" / ".test-db" / "template.sqlite3"
        seen = []
        creation = mock.Mock()
        creation.create_test_db.side_effect = lambda **kwargs: seen.append(
            db.parent.is_dir()
        )

        with mock.patch.dict("os.environ"), mock.patch(
            "django.setup"
        ), mock.patch("django.db.connection") as connection:
            connection.creation = creation
            ci_test_db.migrate(db)

        self.assertEqual([True], seen)

    def test_a_failed_step_keeps_what_it_printed_in_the_log(self):
        verify = _load("verify_test_plan")
        runner = verify.Runner(self.tmp, self.tmp, "head")

        def django(refs):
            # pylint: disable=protected-access
            runner._log("django", "sqlite3.OperationalError: unable to open\n")
            raise RuntimeError("ci_test_db.py migrate failed")

        with mock.patch.object(runner, "django", side_effect=django):
            runner.run([mock.Mock(kind="django", cited="t")])

        log = (self.tmp / "head-django.log").read_text()
        self.assertIn("unable to open", log)
        self.assertIn("ci_test_db.py migrate failed", log)
