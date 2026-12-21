"""The pieces that make CI faster without running fewer tests
(docs/agent-ci-hooks.md, "How CI is split"):

- the change map (scripts/ci_changes.py): which suites a pull request's
  files need;
- backend shards (testrunner.py --shard): disjoint parts that together are
  the whole suite;
- parity (scripts/ci_parity.py): two runs ran the same tests with the same
  results and the same lines;
- reusing a passing test plan (verify_test_plan.py --plan-key);
- the runner's fresh worker clones and failure annotations.

The script tests read the repo checkout, so they skip when only `backend/`
is present (the backend Docker image).
"""

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase
from django.test.runner import DiscoverRunner

import testrunner
from app.tests.test_verification import HAS_REPO, REPO, _load

WORKFLOWS = REPO / ".github" / "workflows"


@unittest.skipUnless(HAS_REPO, "needs the repo checkout")
class ChangeMapTests(SimpleTestCase):
    """A suite is skipped only when no changed file can affect it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.changes = _load("ci_changes")

    def needs(self, *files):
        return {k for k, v in self.changes.suites(list(files)).items() if v}

    def test_backend_runs_for_every_change(self):
        # Backend tests read website pages and data, docs and scripts, and
        # test_docs fails when a doc names a path renamed anywhere.
        for path in (
            "frontend/app/src/pages/fleets/index.astro",
            "frontend/app/src/data/fleet-roles/dps.json",
            "docs/testing/e2e.md",
            "README.md",
            "bot/cogs/timer.py",
            "desktop/src/renderer/app.ts",
            "mobile/package.json",
        ):
            with self.subTest(path=path):
                self.assertIn("backend", self.needs(path))

    def test_website_change_skips_bot_and_voice(self):
        self.assertEqual(
            self.needs(
                "frontend/app/src/pages/fleets/index.astro",
                "frontend/app/src/i18n/ui.ts",
            ),
            {"backend"},
        )

    def test_backend_change_skips_bot_and_voice(self):
        self.assertEqual(self.needs("backend/fleets/models.py"), {"backend"})

    def test_backend_voice_change_runs_voice_too(self):
        self.assertEqual(
            self.needs("backend/voice/views.py"), {"backend", "voice"}
        )

    def test_bot_change_runs_bot(self):
        self.assertEqual(self.needs("bot/cogs/timer.py"), {"backend", "bot"})

    def test_ci_changes_run_everything(self):
        for path in (
            ".github/workflows/pr-check.yml",
            "scripts/ci_changes.py",
            "docker-compose.yml",
            "Dockerfile",
            "new-dir/thing.py",
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    self.needs("frontend/app/src/x.ts", path),
                    {"backend", "bot", "voice"},
                )

    def test_no_changed_files_runs_everything(self):
        self.assertEqual(self.needs(), {"backend", "bot", "voice"})

    def test_ci_local_uses_the_same_path_lists(self):
        ci_local = _load("ci_local")
        self.assertIs(ci_local.BACKEND_READS, self.changes.BACKEND_READS)

    def test_github_output_and_all(self):
        with tempfile.NamedTemporaryFile("r", suffix=".txt") as out:
            with mock.patch.dict("os.environ", {"GITHUB_OUTPUT": out.name}):
                with mock.patch("sys.stdout"):
                    self.changes.main(["--all", "--github-output"])
            self.assertEqual(
                out.read().split(), ["backend=true", "bot=true", "voice=true"]
            )


# CI sets these for the whole run: a runner built inside a test must not
# write over the real run's lists.
CI_ENV = (
    "CI_SHARD",
    "CI_DISCOVERED_TESTS",
    "CI_EXECUTED_TESTS",
    "CI_TEST_TIMINGS_OUT",
)


class WithoutCiEnv(SimpleTestCase):
    def setUp(self):
        clean = {k: v for k, v in os.environ.items() if k not in CI_ENV}
        patcher = mock.patch.dict("os.environ", clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)


class ShardTests(WithoutCiEnv):
    """Shards are disjoint, cover the whole suite and are balanced."""

    def test_module_of_strips_the_backend_prefix(self):
        self.assertEqual(
            testrunner.module_of("backend.fleets.tests.test_x.Cls.test_y"),
            "fleets.tests.test_x",
        )
        self.assertEqual(
            testrunner.module_of("fleets.tests.test_x.Cls.test_y"),
            "fleets.tests.test_x",
        )
        self.assertEqual(
            testrunner.module_of("broken_module.x"), "broken_module"
        )

    def test_parse_shard(self):
        self.assertEqual(testrunner.parse_shard("2/3"), (2, 3))
        self.assertIsNone(testrunner.parse_shard(None))
        for bad in ("0/3", "4/3", "x/3"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                testrunner.parse_shard(bad)

    def test_assignment_is_deterministic_complete_and_balanced(self):
        weights = {f"m{i}": float(i % 7 + 1) for i in range(60)}
        first = testrunner.assign_shards(weights, 3)
        self.assertEqual(first, testrunner.assign_shards(dict(weights), 3))
        self.assertEqual(set(first), set(weights))
        loads = [
            sum(w for m, w in weights.items() if first[m] == i)
            for i in (1, 2, 3)
        ]
        self.assertLessEqual(max(loads) - min(loads), max(weights.values()))

    def test_unrecorded_modules_get_a_weight_by_test_count(self):
        weights = testrunner.module_weights(
            ["a.tests.T.t1", "a.tests.T.t2", "b.tests.T.t1"], {"b.tests": 9.0}
        )
        self.assertEqual(
            weights,
            {
                "a.tests": 2 * testrunner.DEFAULT_SECONDS_PER_TEST,
                "b.tests": 9.0,
            },
        )

    def test_recorded_timings_cover_the_suite(self):
        timings = testrunner.load_timings()
        self.assertGreater(len(timings), 100)
        self.assertIn("fleets.test_import_cycles", timings)

    def test_shards_run_every_test_exactly_once(self):
        labels = ["app.tests.test_eve_time", "app.tests.test_links"]
        whole = {
            t.id() for t in DiscoverRunner(verbosity=0).build_suite(labels)
        }
        seen = []
        with tempfile.TemporaryDirectory() as tmp:
            for index in (1, 2):
                listed = Path(tmp) / f"discovered-{index}.txt"
                with mock.patch.dict(
                    "os.environ", {"CI_DISCOVERED_TESTS": str(listed)}
                ):
                    runner = testrunner.SafeRunner(
                        verbosity=0, shard=f"{index}/2", parallel=1
                    )
                    seen += [t.id() for t in runner.build_suite(labels)]
                self.assertEqual(set(listed.read_text().split()), whole)
        self.assertEqual(sorted(seen), sorted(whole))

    def test_shard_keeps_the_parallel_suite(self):
        runner = testrunner.SafeRunner(verbosity=0, shard="1/1", parallel=2)
        suite = runner.build_suite(
            ["app.tests.test_eve_time", "app.tests.test_links"]
        )
        self.assertEqual(type(suite).__name__, "ParallelTestSuite")

    def test_a_runner_built_in_a_test_leaves_the_real_lists_alone(self):
        # CI sets CI_DISCOVERED_TESTS for the whole run. A sharded runner
        # built here once wrote its 20 tests over the real run's list.
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / "discovered-tests.txt"
            real.write_text("the real list\n")
            with mock.patch.dict(
                "os.environ", {"CI_DISCOVERED_TESTS": str(real)}
            ):
                WithoutCiEnv.setUp(self)
                testrunner.SafeRunner(verbosity=0, shard="1/1").build_suite(
                    ["app.tests.test_eve_time"]
                )
            self.assertEqual(real.read_text(), "the real list\n")

    def test_shard_option_and_environment(self):
        with mock.patch.dict("os.environ", {"CI_SHARD": "2/4"}):
            self.assertEqual(testrunner.SafeRunner(verbosity=0).shard, (2, 4))
        self.assertIsNone(testrunner.SafeRunner(verbosity=0).shard)

    def test_without_shard_the_suite_is_unchanged(self):
        labels = ["app.tests.test_eve_time"]
        self.assertEqual(
            [
                t.id()
                for t in testrunner.SafeRunner(verbosity=0).build_suite(labels)
            ],
            [t.id() for t in DiscoverRunner(verbosity=0).build_suite(labels)],
        )


class RunnerTests(WithoutCiEnv):
    def test_remove_worker_clones_keeps_the_migrated_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in (
                "test_db.sqlite3",
                "test_db_1.sqlite3",
                "test_db_12.sqlite3",
                "test_db_backup.sqlite3",
            ):
                (Path(tmp) / name).write_text("x")
            removed = testrunner.remove_worker_clones(
                str(Path(tmp) / "test_db.sqlite3")
            )
            self.assertEqual(
                sorted(p.name for p in removed),
                ["test_db_1.sqlite3", "test_db_12.sqlite3"],
            )
            self.assertEqual(
                sorted(p.name for p in Path(tmp).iterdir()),
                ["test_db.sqlite3", "test_db_backup.sqlite3"],
            )
        self.assertEqual(testrunner.remove_worker_clones(None), [])
        self.assertEqual(testrunner.remove_worker_clones(":memory:"), [])

    def test_annotation_names_the_test_and_the_local_command(self):
        line = testrunner.annotation(
            "backend.fleets.tests.test_x.FleetTests.test_y",
            "Failure",
            "Traceback\n  ...\nAssertionError: 1 != 2",
        )
        self.assertTrue(
            line.startswith(
                "::error title=fleets.tests.test_x.FleetTests.test_y::"
            )
        )
        self.assertIn("Failure: AssertionError: 1 != 2%0A", line)
        self.assertIn(
            "manage.py test fleets.tests.test_x.FleetTests.test_y --settings=app.settings_test",
            line,
        )
        self.assertNotIn("\n", line)

    def test_annotations_stop_at_the_limit(self):
        class Fake:
            def __init__(self, i):
                self.test_id, self.status, self.message = (
                    f"a.T.t{i}",
                    "Error",
                    "boom",
                )

        with mock.patch.object(
            testrunner, "results", [Fake(i) for i in range(12)]
        ):
            with mock.patch("builtins.print") as printed:
                testrunner.Runner(verbosity=0).print_annotations()
        lines = [c.args[0] for c in printed.call_args_list]
        self.assertEqual(len(lines), testrunner.MAX_ANNOTATIONS + 1)
        self.assertIn("2 more failing tests", lines[-1])

    def test_every_outcome_is_recorded_once(self):
        class Outcomes(unittest.TestCase):
            def test_pass(self):
                pass

            def test_subtests_fail(self):
                for i in range(3):
                    with self.subTest(i=i):
                        self.assertEqual(i, 99)

            @unittest.expectedFailure
            def test_expected(self):
                self.fail("known")

            @unittest.expectedFailure
            def test_unexpected(self):
                pass

            @unittest.skip("not here")
            def test_skipped(self):
                pass

        with mock.patch.object(testrunner, "results", []):
            testrunner.InnerRunner(stream=io.StringIO(), verbosity=0).run(
                unittest.defaultTestLoader.loadTestsFromTestCase(Outcomes)
            )
            got = {
                r.test_id.rsplit(".", 1)[-1]: r.status
                for r in testrunner.results
            }
            self.assertEqual(len(testrunner.results), 5)
        self.assertEqual(
            got,
            {
                "test_pass": "Success",
                "test_subtests_fail": "Failure",
                "test_expected": "Success",
                "test_unexpected": "Failure",
                "test_skipped": "Skipped",
            },
        )

    def test_write_executed_lists_full_ids_and_results(self):
        class Fake:
            def __init__(self, test_id, status):
                self.test_id, self.status = test_id, status

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "executed.txt"
            testrunner.write_executed(
                str(path), [Fake("b.T.t", "Success"), Fake("a.T.t", "Failure")]
            )
            self.assertEqual(
                path.read_text(), "a.T.t\tFailure\nb.T.t\tSuccess\n"
            )

    def test_timing_recorder_adds_up_each_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = unittest.TestCase.__call__
            try:
                recorder = testrunner.TimingRecorder(str(Path(tmp) / "t.json"))

                class Sample(unittest.TestCase):
                    def test_a(self):
                        pass

                    def test_b(self):
                        pass

                unittest.TextTestRunner(stream=io.StringIO()).run(
                    unittest.defaultTestLoader.loadTestsFromTestCase(Sample)
                )
            finally:
                unittest.TestCase.__call__ = original
            recorder.write()
            data = json.loads((Path(tmp) / "t.json").read_text())
        self.assertEqual(
            list(data), [testrunner.module_of(Sample("test_a").id())]
        )

    def test_test_settings_cap_local_workers(self):
        if not os.environ.get("CI"):
            self.assertTrue(os.environ.get("DJANGO_TEST_PROCESSES"))
        self.assertEqual(settings.TEST_RUNNER, "testrunner.SafeRunner")


@unittest.skipUnless(HAS_REPO, "needs the repo checkout")
class ParityTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.parity = _load("ci_parity")

    def write(self, tmp, name, text):
        path = Path(tmp) / name
        path.write_text(text)
        return str(path)

    def run_main(self, argv):
        with mock.patch("builtins.print") as printed:
            code = self.parity.main(argv)
        return code, "\n".join(str(c.args[0]) for c in printed.call_args_list)

    def test_shards_equal_to_one_run_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref = self.write(
                tmp, "ref", "a.T.t\tSuccess\nb.T.t\tSuccess\nc.T.t\tSkipped\n"
            )
            s1 = self.write(tmp, "s1", "a.T.t\tSuccess\nc.T.t\tSkipped\n")
            s2 = self.write(tmp, "s2", "b.T.t\tSuccess\n")
            code, out = self.run_main(
                ["tests", "--left", ref, "--right", s1, s2]
            )
        self.assertEqual(code, 0, out)

    def test_missing_extra_changed_and_duplicated_tests_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref = self.write(tmp, "ref", "a.T.t\tSuccess\nb.T.t\tSuccess\n")
            s1 = self.write(tmp, "s1", "a.T.t\tFailure\nz.T.t\tSuccess\n")
            s2 = self.write(tmp, "s2", "z.T.t\tSuccess\n")
            code, out = self.run_main(
                ["tests", "--left", ref, "--right", s1, s2]
            )
        self.assertEqual(code, 1)
        self.assertIn("only in the reference run", out)
        self.assertIn("b.T.t", out)
        self.assertIn("only in the new run", out)
        self.assertIn("a.T.t: Success -> Failure", out)
        self.assertIn("test in more than one file: z.T.t", out)

    def test_shards_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            found = self.write(tmp, "found", "a.T.t\nb.T.t\nc.T.t\n")
            s1 = self.write(tmp, "s1", "a.T.t\tSuccess\nb.T.t\tFailure\n")
            s2 = self.write(tmp, "s2", "c.T.t\tSuccess\n")
            ok = self.run_main(
                ["shards", "--discovered", found, found, "--executed", s1, s2]
            )
            s3 = self.write(tmp, "s3", "c.T.t\tSuccess\nx.T.t\tSuccess\n")
            short = self.write(tmp, "s4", "a.T.t\tSuccess\n")
            bad = self.run_main(
                ["shards", "--discovered", found, "--executed", short, s3, s3]
            )
        self.assertEqual(ok[0], 0, ok[1])
        self.assertEqual(bad[0], 1)
        self.assertIn("ran in more than one shard: c.T.t", bad[1])
        self.assertIn("1 discovered test(s) ran in no shard", bad[1])
        self.assertIn("ran that discovery did not list", bad[1])

    def test_coverage_python_and_istanbul(self):
        py = {"totals": {}, "files": {"a.py": {"executed_lines": [1, 2, 3]}}}
        py2 = {"totals": {}, "files": {"a.py": {"executed_lines": [1, 2]}}}
        js = {
            "/s/x.ts": {
                "statementMap": {
                    "0": {"start": {"line": 4}},
                    "1": {"start": {"line": 9}},
                },
                "s": {"0": 3, "1": 0},
            }
        }
        self.assertEqual(self.parity.executed_lines(js), {"/s/x.ts": {4}})
        self.assertEqual(self.parity.compare_coverage(py, py), [])
        problems = self.parity.compare_coverage(py, py2)
        self.assertEqual(len(problems), 1)
        self.assertIn("only in the reference run [3]", problems[0])
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "a.json", json.dumps(py))
            b = self.write(tmp, "b.json", json.dumps(py2))
            self.assertEqual(
                self.run_main(["coverage", "--left", a, "--right", a])[0], 0
            )
            self.assertEqual(
                self.run_main(["coverage", "--left", a, "--right", b])[0], 1
            )

    def test_e2e_results(self):
        left = {"results": [{"name": "GET / as member", "status": "passed"}]}
        right = {"results": [{"name": "GET / as member", "status": "failed"}]}
        with tempfile.TemporaryDirectory() as tmp:
            a = self.write(tmp, "a.json", json.dumps(left))
            b = self.write(tmp, "b.json", json.dumps(right))
            self.assertEqual(
                self.run_main(["e2e", "--left", a, "--right", a])[0], 0
            )
            code, out = self.run_main(["e2e", "--left", a, "--right", b])
        self.assertEqual(code, 1)
        self.assertIn("passed -> failed", out)

    def e2e_files(self, tmp, *shards, discovered=("x > a", "x > b")):
        return [
            self.write(
                tmp,
                f"{number}.json",
                json.dumps(
                    {
                        "discovered": list(discovered),
                        "results": [
                            {"name": name, "status": "passed"}
                            for name in names
                        ],
                    }
                ),
            )
            for number, names in enumerate(shards)
        ]

    def test_e2e_shards_compare_as_one_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            whole, one, two = self.e2e_files(
                tmp, ["x > a", "x > b"], ["x > a"], ["x > b"]
            )
            args = ["e2e", "--left", whole, "--right"]
            self.assertEqual(self.run_main([*args, one, two])[0], 0)
            code, out = self.run_main([*args, one])
            self.assertEqual(code, 1)
            self.assertIn("x > b", out)
            code, out = self.run_main([*args, whole, two])
            self.assertEqual(code, 1)
            self.assertIn("test in more than one file: x > b", out)

    def test_e2e_shards_ran_every_test_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            whole, one, two = self.e2e_files(
                tmp, ["x > a", "x > b"], ["x > a"], ["x > b"]
            )
            args = ["e2e-shards", "--executed"]
            self.assertEqual(self.run_main([*args, one, two])[0], 0)
            code, out = self.run_main([*args, two])
            self.assertEqual(code, 1)
            self.assertIn("ran in no shard", out)
            code, out = self.run_main([*args, whole, one])
            self.assertEqual(code, 1)
            self.assertIn("ran in more than one shard: x > a", out)
            # Results from a run that listed nothing show nothing.
            (blank,) = self.e2e_files(tmp, [], discovered=())
            self.assertEqual(self.run_main([*args, blank])[0], 1)


PLAN = """## Test plan

| Behaviour | Test |
| --- | --- |
| Shards cover the suite | `backend/app/tests/test_ci_speedup.py::ShardTests::test_shards_run_every_test_exactly_once` |

- [ ] No behaviour changed

## Docs
{docs}
"""


@unittest.skipUnless(HAS_REPO, "needs the repo checkout")
class TestPlanReuseTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.verify = _load("verify_test_plan")

    def test_plan_key_ignores_edits_outside_the_plan(self):
        key = self.verify.plan_key(PLAN.format(docs="none"))
        self.assertEqual(
            key, self.verify.plan_key(PLAN.format(docs="README updated"))
        )

    def test_plan_key_changes_with_the_tests_or_the_box(self):
        key = self.verify.plan_key(PLAN.format(docs=""))
        other_test = PLAN.replace("test_shards_run", "test_shard_keeps")
        ticked = PLAN.replace("- [ ] No behaviour", "- [x] No behaviour")
        self.assertNotEqual(
            key, self.verify.plan_key(other_test.format(docs=""))
        )
        self.assertNotEqual(key, self.verify.plan_key(ticked.format(docs="")))
        with mock.patch.dict("os.environ", {"PR_DRAFT": "true"}):
            self.assertNotEqual(
                key, self.verify.plan_key(PLAN.format(docs=""))
            )

    def test_sides_then_decide(self):
        body = PLAN.format(docs="")
        cited = (
            "backend/app/tests/test_ci_speedup.py::ShardTests::"
            "test_shards_run_every_test_exactly_once"
        )
        with tempfile.TemporaryDirectory() as tmp:
            body_file = Path(tmp) / "body.md"
            body_file.write_text(body)
            head, base = Path(tmp) / "head.json", Path(tmp) / "base.json"
            fake = mock.Mock()
            fake.return_value.run.side_effect = [
                {cited: "passed"},
                {cited: "missing"},
            ]
            with mock.patch.object(
                self.verify, "Runner", fake
            ), mock.patch.object(
                self.verify, "base_tree", return_value=(Path(tmp), "abc123")
            ), mock.patch.object(
                self.verify.ci_local, "_state_dir", return_value=Path(tmp)
            ), mock.patch.object(
                self.verify.ci_local,
                "changed_files",
                return_value=["backend/app/tests/test_ci_speedup.py"],
            ), mock.patch(
                "builtins.print"
            ):
                argv = ["--body-file", str(body_file)]
                self.assertEqual(
                    self.verify.main(
                        argv + ["--side", "head", "--results-out", str(head)]
                    ),
                    0,
                )
                self.assertEqual(
                    self.verify.main(
                        argv + ["--side", "base", "--results-out", str(base)]
                    ),
                    0,
                )
                self.assertEqual(
                    json.loads(head.read_text()), {cited: "passed"}
                )
                self.assertEqual(
                    self.verify.main(
                        argv + ["--decide", str(head), str(base)]
                    ),
                    0,
                )
                # Both sides passing shows nothing: the rule fails.
                base.write_text(json.dumps({cited: "passed"}))
                self.assertEqual(
                    self.verify.main(
                        argv + ["--decide", str(head), str(base)]
                    ),
                    1,
                )

    def test_side_needs_results_out(self):
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            self.verify.main(["--side", "head"])


@unittest.skipUnless(HAS_REPO, "needs the repo checkout")
class WorkflowTests(SimpleTestCase):
    """Each speedup has a repository variable that turns it off."""

    def read(self, name):
        return (WORKFLOWS / name).read_text(encoding="utf-8")

    def test_kill_switches(self):
        pr_check = self.read("pr-check.yml")
        for switch in (
            "CI_SKIP_BY_PATH",
            "CI_BACKEND_SHARDS",
            "CI_COVERAGE_CORE",
        ):
            with self.subTest(switch=switch):
                self.assertIn(f"vars.{switch}", pr_check)
        self.assertIn("vars.CI_E2E_CONCURRENCY", self.read("e2e.yml"))
        self.assertIn("vars.CI_TEST_PLAN_REUSE", self.read("verification.yml"))

    def test_backend_shards_are_checked_and_combined(self):
        pr_check = self.read("pr-check.yml")
        self.assertIn('--shard "$SHARD"', pr_check)
        self.assertIn("ci_parity.py shards", pr_check)
        self.assertIn("check_diff_coverage.py", pr_check)

    def test_e2e_shards_are_checked(self):
        e2e = self.read("e2e.yml")
        self.assertIn("vars.CI_E2E_SHARDS", e2e)
        self.assertIn('--shard "$SHARD"', e2e)
        self.assertIn("ci_parity.py e2e-shards", e2e)

    def test_test_db_cache_keys_match(self):
        # Every workflow restores the database pr-check.yml saves.
        for name in ("pr-check.yml", "e2e.yml", "verification.yml"):
            with self.subTest(workflow=name):
                self.assertIn(
                    "test-db-${{ runner.os }}-py3.10-", self.read(name)
                )
        self.assertNotIn(
            "py3.12-${{", "".join(self.read(n) for n in ("pr-check.yml",))
        )


if __name__ == "__main__":  # pragma: no cover
    sys.exit(unittest.main())
