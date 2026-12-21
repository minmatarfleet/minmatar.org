"""Test runners for the backend suite.

`SafeRunner` is the default for the test settings (`TEST_RUNNER`). It adds,
to Django's runner:

- `--shard I/N`: run one of N disjoint parts of the suite. Every shard
  discovers the whole suite the same way and keeps the test modules assigned
  to it, so the shards together run exactly the tests one run would
  (docs/agent-ci-hooks.md). Modules are balanced by the seconds recorded in
  `ci_test_timings.json`.
- `CI_EXECUTED_TESTS=<file>`: write the full id and result of every test
  that ran, for `scripts/ci_parity.py`. With `--shard`,
  `CI_DISCOVERED_TESTS=<file>` also lists every test discovery found, so
  `ci_parity.py shards` can check the shards ran each one exactly once.
- `CI_TEST_TIMINGS_OUT=<file>`: record seconds per test module, to refresh
  `ci_test_timings.json`.
- With `--keepdb`, the parallel workers' database clones are made again
  from the migrated database on every run: Django would otherwise reuse
  clones left by an earlier run, with an older schema.

`Runner` (CI: `--testrunner=testrunner.Runner`) also writes testresults.txt,
the job summary, and a GitHub annotation for each failing test with the
command that runs it locally.
"""

import json
import logging
import os
import time
import unittest
from collections import defaultdict
from pathlib import Path
from unittest import TestCase, TextTestResult, TextTestRunner

from django.conf import settings
from django.test.runner import DiscoverRunner, partition_suite_by_case

log = logging.getLogger(__name__)

TIMINGS_FILE = Path(__file__).resolve().parent / "ci_test_timings.json"
# Seconds a test module with no recorded time is assumed to take, per test.
DEFAULT_SECONDS_PER_TEST = 0.06
# GitHub shows at most 10 error annotations per step.
MAX_ANNOTATIONS = 10

results = []


def module_of(test_id: str) -> str:
    """The test module of a test id, without the `backend.` prefix full
    discovery gives it: `fleets.tests.test_x` for
    `backend.fleets.tests.test_x.FleetTests.test_y`."""
    parts = test_id.removeprefix("backend.").split(".")
    # A unittest id is module(s) + class + method; a load failure
    # (unittest.loader._FailedTest) is module + name.
    return ".".join(parts[:-2]) if len(parts) > 2 else parts[0]


def parse_shard(value: str | None) -> tuple[int, int] | None:
    """`"2/3"` -> (2, 3). None for no sharding."""
    if not value:
        return None
    index, _, total = value.partition("/")
    shard = (int(index), int(total))
    if not 1 <= shard[0] <= shard[1]:
        raise ValueError(f"--shard {value}: expected I/N with 1 <= I <= N")
    return shard


def assign_shards(weights: dict[str, float], total: int) -> dict[str, int]:
    """Module -> shard number (1-based), heaviest module first onto the
    lightest shard. The same weights always give the same assignment."""
    loads = [0.0] * total
    assigned = {}
    for module in sorted(weights, key=lambda m: (-weights[m], m)):
        shard = min(range(total), key=lambda i: (loads[i], i))
        loads[shard] += weights[module]
        assigned[module] = shard + 1
    return assigned


def module_weights(
    test_ids: list[str], recorded: dict[str, float]
) -> dict[str, float]:
    """Seconds per module: the recorded time, else a default per test."""
    counts: dict[str, int] = defaultdict(int)
    for test_id in test_ids:
        counts[module_of(test_id)] += 1
    return {
        module: recorded.get(module, count * DEFAULT_SECONDS_PER_TEST)
        for module, count in counts.items()
    }


def load_timings() -> dict[str, float]:
    try:
        return json.loads(TIMINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def annotation(test_id: str, status: str, message: str) -> str:
    """A GitHub workflow command that shows a failing test on the run and in
    the checks API, with the command that runs it locally."""
    label = test_id.removeprefix("backend.")
    first_line = (message.strip().splitlines() or [""])[-1][:300]
    body = (
        f"{status}: {first_line}\n"
        "Run it locally from backend/: pipenv run python manage.py test "
        f"{label} --settings=app.settings_test"
    )
    escaped = body.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    title = label.replace(":", " ").replace(",", " ")
    return f"::error title={title}::{escaped}"


class TimingRecorder:
    """Seconds per test module, recorded in whichever process runs the test.

    The parallel runner runs tests in forked workers, so the parent can't
    time them; each process appends to its own file and the parent adds
    them up at the end."""

    def __init__(self, out: str):
        self.out = Path(out)
        self.dir = self.out.with_suffix(".parts")
        self.dir.mkdir(parents=True, exist_ok=True)
        original = unittest.TestCase.__call__
        folder = self.dir

        def timed(test, *args, **kwargs):
            started = time.perf_counter()
            try:
                return original(test, *args, **kwargs)
            finally:
                with open(
                    folder / f"{os.getpid()}.tsv", "a", encoding="utf-8"
                ) as f:
                    f.write(
                        f"{module_of(test.id())}\t"
                        f"{time.perf_counter() - started:.4f}\n"
                    )

        unittest.TestCase.__call__ = timed

    def write(self):
        seconds: dict[str, float] = defaultdict(float)
        for part in self.dir.glob("*.tsv"):
            for line in part.read_text(encoding="utf-8").splitlines():
                module, _, value = line.partition("\t")
                seconds[module] += float(value)
        self.out.write_text(
            json.dumps(
                {m: round(s, 2) for m, s in sorted(seconds.items())},
                indent=1,
            )
            + "\n",
            encoding="utf-8",
        )


class SafeRunner(DiscoverRunner):
    """Django's runner with shards, an executed-tests list, timings and
    fresh worker clones (see the module docstring)."""

    def __init__(self, *args, shard=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.shard = parse_shard(shard or os.environ.get("CI_SHARD"))
        timings_out = os.environ.get("CI_TEST_TIMINGS_OUT")
        self.timings = TimingRecorder(timings_out) if timings_out else None

    @classmethod
    def add_arguments(cls, parser):
        super().add_arguments(parser)
        parser.add_argument(
            "--shard",
            help="Run part I of N of the suite, e.g. 2/3.",
        )

    def build_suite(self, test_labels=None, **kwargs):
        if not self.shard:
            return super().build_suite(test_labels, **kwargs)
        parallel, self.parallel = self.parallel, 1
        try:
            suite = super().build_suite(test_labels, **kwargs)
        finally:
            self.parallel = parallel
        tests = list(suite)
        index, total = self.shard
        assigned = assign_shards(
            module_weights([t.id() for t in tests], load_timings()), total
        )
        mine = [t for t in tests if assigned[module_of(t.id())] == index]
        discovered = os.environ.get("CI_DISCOVERED_TESTS")
        if discovered:
            Path(discovered).write_text(
                "".join(f"{i}\n" for i in sorted(t.id() for t in tests)),
                encoding="utf-8",
            )
        self.log(
            f"Shard {index}/{total}: {len(mine)} of {len(tests)} test(s)."
        )
        suite = self.test_suite(mine)
        # The rest of Django's build_suite, for the shard's tests.
        if self.parallel > 1:
            subsuites = partition_suite_by_case(suite)
            processes = min(self.parallel, len(subsuites))
            self.parallel = processes
            if processes > 1:
                suite = self.parallel_test_suite(
                    subsuites,
                    processes,
                    self.failfast,
                    self.debug_mode,
                    self.buffer,
                )
        return suite

    def setup_databases(self, **kwargs):
        if self.keepdb and self.parallel > 1:
            remove_worker_clones(
                settings.DATABASES["default"].get("TEST", {}).get("NAME")
            )
        return super().setup_databases(**kwargs)

    def run_tests(self, test_labels, **kwargs):
        result = super().run_tests(test_labels, **kwargs)
        if self.timings:
            self.timings.write()
        return result


def remove_worker_clones(name) -> list[Path]:
    """Delete the parallel workers' clones of the SQLite test database
    `name` (`test_db_1.sqlite3`, ...), so Django clones the migrated one
    again."""
    if not name or str(name).startswith(":memory:"):
        return []
    path = Path(name)
    removed = []
    for clone in path.parent.glob(f"{path.stem}_*{path.suffix}"):
        if clone.stem.removeprefix(f"{path.stem}_").isdigit():
            clone.unlink(missing_ok=True)
            removed.append(clone)
    return removed


class IndividualResult:
    """Represents the result of a single test scenario"""

    def __init__(self, test: TestCase, status: str, message: str = ""):
        self.test_id = test.id()
        self.test_method = getattr(test, "_testMethodName", "").removeprefix(
            "test_"
        )
        self.module = self.module_name(test.__module__)
        self.status = status
        self.message = message

    def module_name(self, module: str) -> str:
        """Returns a short version of a module name"""
        s = module.removeprefix("backend.")
        n = s.find(".")
        if n >= 0:
            return s[0:n]
        else:
            return s

    def __str__(self):
        return f"{self.module} > {self.test_method} ({self.status})"

    def __lt__(self, other):
        return self.module < other.module or (
            self.module == other.module
            and self.test_method < other.test_method
        )


class CustomTestResult(TextTestResult):
    """Custom test result handler"""

    def addSuccess(self, test):
        super().addSuccess(test)
        results.append(IndividualResult(test, "Success"))

    def addError(self, test, err):
        super().addError(test, err)
        results.append(
            IndividualResult(
                test, "Error", self._exc_info_to_string(err, test)
            )
        )

    def addFailure(self, test, err):
        super().addFailure(test, err)
        results.append(
            IndividualResult(
                test, "Failure", self._exc_info_to_string(err, test)
            )
        )

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        results.append(IndividualResult(test, "Skipped"))

    def addSubTest(self, test, subtest, err):
        # A failing subtest fails its test without calling addFailure, and
        # the test then gets no addSuccess: record it once, as a failure.
        super().addSubTest(test, subtest, err)
        if err is not None and not any(
            r.test_id == test.id() for r in results
        ):
            results.append(
                IndividualResult(
                    test, "Failure", self._exc_info_to_string(err, test)
                )
            )

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        results.append(IndividualResult(test, "Success"))

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        results.append(IndividualResult(test, "Failure"))


class InnerRunner(TextTestRunner):
    """Inner runner called by main TestRunner"""

    def run(self, test):
        self.resultclass = CustomTestResult
        result = super().run(test)
        return result


def write_executed(path: str, items: list[IndividualResult]) -> None:
    """One line per test that ran: its full id, a tab, its result."""
    lines = sorted(f"{r.test_id}\t{r.status}" for r in items)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


class Runner(SafeRunner):
    """
    A custom test runner that reports more structured results

    The standard Django test runner doesn't provide a full
    summary of all the tests that were run at the end, so this
    TestRunner adds that.

    Use the `--test-runner` parameter to enable it.

    `python ./manage.py test --testrunner="testrunner.Runner"`

    The Django runner is itself a wrapper around an internal
    runner, so this class does the same so that minimal changes
    are needed.
    """

    test_runner = InnerRunner

    def run_tests(self, test_labels, **kwargs):
        """Override parent to report results afterwards"""

        log.info("Using custom TestRunner...")
        result = super().run_tests(test_labels, **kwargs)

        with open("testresults.txt", mode="w", encoding="utf-8") as f:
            self.report_results(f)

        print("Test results written to testsresults.txt")

        executed = os.environ.get("CI_EXECUTED_TESTS")
        if executed:
            write_executed(executed, results)

        if os.environ.get("GITHUB_ACTIONS"):
            self.print_annotations()

        self.write_markdown_job_summary()

        return result

    def print_annotations(self):
        failing = [r for r in results if r.status in ("Failure", "Error")]
        for r in failing[:MAX_ANNOTATIONS]:
            print(annotation(r.test_id, r.status, r.message))
        if len(failing) > MAX_ANNOTATIONS:
            print(
                f"::error title=More failing tests::"
                f"{len(failing) - MAX_ANNOTATIONS} more failing tests: "
                "see testresults.txt"
            )

    # pylint: disable=W1405

    def report_results(self, f):
        """Report the results of the test suite"""

        results.sort()

        module_width, method_width = self.calc_col_widths()
        total_width = module_width + method_width + 9

        print("=" * total_width, file=f)
        print(
            f"{'MODULE':{module_width}} {'TEST':{method_width}} RESULT", file=f
        )
        print("-" * total_width, file=f)

        success_count = 0

        for result in results:
            print(
                f"{result.module:{module_width}} {result.test_method:{method_width}} {result.status}",
                file=f,
            )
            if result.status == "Success":
                success_count += 1

        print("-" * total_width, file=f)
        print(f"{success_count} out of {len(results)} tests passed.", file=f)
        print("=" * total_width, file=f)

    def calc_col_widths(self):
        """Calculate the widths of the columns to display"""
        module_width = 0
        method_width = 0

        for result in results:
            module_width = max(module_width, len(result.module))
            method_width = max(method_width, len(result.test_method))

        module_width += 2
        method_width += 2
        return module_width, method_width

    def write_markdown_job_summary(self):
        output_file = os.environ.get("GITHUB_STEP_SUMMARY")
        if not output_file:
            print("GITHUB_STEP_SUMMARY not set, not writing summary")
            return

        success_count = 0
        fail_count = 0
        error_count = 0

        for result in results:
            if result.status == "Success":
                success_count += 1
            if result.status == "Error":
                error_count += 1
            if result.status == "Failure":
                fail_count += 1

        failing = [r for r in results if r.status in ("Failure", "Error")]
        lines = "".join(
            f"| `{r.test_id.removeprefix('backend.')}` | {r.status} |\n"
            for r in failing[:50]
        )
        failures = (
            "\n#### Failing tests\n| Test | Result |\n| ---- | ---- |\n"
            + lines
            if failing
            else ""
        )

        # Build content and write in one atomic print statement
        # to avoid any mingling of content with parallel processes.

        content = (
            "### Backend test results \n"
            "| Pass :white_check_mark: | Fail :x: | Error :large_orange_diamond: | Total :large_blue_circle: |\n"
            "| ---- | ---- | ----- | ----- |\n"
            f"| {success_count} | {fail_count} | {error_count} | {len(results)} |\n"
            f"{failures}"
        )

        with open(output_file, mode="a", encoding="utf-8") as f:
            print(content, file=f)

        print("Markdown summary written to", output_file)
