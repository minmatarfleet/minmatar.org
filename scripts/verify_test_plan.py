#!/usr/bin/env python3
"""Run the tests a pull request's test plan names, here and on the base branch.

check_pull_request.py checks that the plan names real tests. This script
shows they mean something:

1. Every named test passes on this branch.
2. When the plan says the pull request changes behaviour, at least one of
   the named tests in files the pull request adds or changes fails on the
   base branch (with this branch's test files copied in). A test that
   passes without the change doesn't show the change.

The base branch is checked out in a reused worktree under the git
directory (ci_local/base-tree), and gets the changed test files (anything
under a tests/ or testing/ directory, *test*.py, desktop/test/) from this
working tree. e2e tests run this branch's harness against the base
branch's servers (`run.mjs --root`).

    python3 scripts/verify_test_plan.py --body-file body.md
    python3 scripts/verify_test_plan.py              # $PR_BODY, else the PR's
    python3 scripts/verify_test_plan.py --head-only  # skip the base run

CI runs the two sides in parallel jobs and decides in a third:

    verify_test_plan.py --side head --results-out head.json
    verify_test_plan.py --side base --results-out base.json
    verify_test_plan.py --decide head.json base.json

`--plan-key` prints a key for the plan (the tests it names and whether it
says behaviour changed), so CI can reuse a result when an edit to the
description leaves the plan as it was.

The description comes from --body-file, $PR_BODY, or `gh pr view` for this
branch; with none (no pull request yet) there is nothing to verify. Prints
a table, writes it to $GITHUB_STEP_SUMMARY, and exits 1 when a rule fails.
Standard library only. docs/testing/verification.md describes the process.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import check_pull_request  # noqa: E402  pylint: disable=wrong-import-position
import ci_local  # noqa: E402  pylint: disable=wrong-import-position
import test_plan  # noqa: E402  pylint: disable=wrong-import-position

ROOT = HERE.parent
TEST_SUPPORT = re.compile(
    r"(^|/)(tests?|testing)/"
    r"|(^|/)test[^/]*\.py$"
    r"|_test\.py$"
    r"|\.(test|spec)\.[cm]?[jt]sx?$"
    r"|\.e2e\.mjs$"
)
# `test_x (fleets.tests.test_x.Class.test_x) ... ok` (3.11+) or
# `test_x (fleets.tests.test_x.Class) ... ok` (3.10). Output the test prints
# (or its docstring) can come between the name and the status.
UNITTEST_HEAD = re.compile(r"^(\w+) \(([\w.]+)\)")
UNITTEST_STATUS = re.compile(
    r"(?:^|\.\.\. )(ok|FAIL|ERROR|skipped\b.*|expected failure|unexpected success)$"
)
TAP_LINE = re.compile(r"^(\s*)(ok|not ok) \d+ - (.*?)(?: # .*)?$")
TAP_SUBTEST = re.compile(r"^(\s*)# Subtest: (.*)$")
PASSED, FAILED, MISSING, SKIPPED = "passed", "failed", "missing", "skipped"
EXCERPT = 60


# --- Where the description comes from ---------------------------------------


def read_body(body_file: str | None) -> str | None:
    if body_file:
        return Path(body_file).read_text(encoding="utf-8")
    if os.environ.get("PR_BODY"):
        return os.environ["PR_BODY"]
    if not shutil.which("gh"):
        return None
    done = subprocess.run(
        ["gh", "pr", "view", "--json", "body"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        return None
    return json.loads(done.stdout).get("body") or None


# --- Running tests ----------------------------------------------------------


def _run(cmd, cwd, env=None, timeout=3600) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=cwd,
        env={**os.environ, "PIPENV_VERBOSITY": "-1", **(env or {})},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        text=True,
        errors="replace",
        timeout=timeout,
    )


def unittest_results(output: str) -> dict[str, str]:
    """{dotted label: passed/failed/skipped} from verbose unittest output."""
    found, pending = {}, None
    for line in output.splitlines():
        head = UNITTEST_HEAD.match(line)
        if head:
            name, where = head.groups()
            pending = where if where.endswith("." + name) else f"{where}.{name}"
        if pending is None:
            continue
        status = UNITTEST_STATUS.search(line.rstrip())
        if status:
            word = status.group(1)
            found[pending] = (
                PASSED if word == "ok" else SKIPPED if word.startswith("skipped") else FAILED
            )
            pending = None
    return found


def tap_results(output: str) -> dict[str, str]:
    """{`describe > test` title: status} from node:test TAP output."""
    found, open_tests = {}, []
    for line in output.splitlines():
        sub = TAP_SUBTEST.match(line)
        if sub:
            open_tests.append((len(sub.group(1)), sub.group(2).strip()))
            continue
        result = TAP_LINE.match(line)
        if not result:
            continue
        indent, ok, title = len(result.group(1)), result.group(2), result.group(3)
        parents = [t for depth, t in open_tests if depth < indent]
        status = PASSED if ok == "ok" else FAILED
        if ok == "ok" and re.search(r"# (SKIP|TODO)\b", line, re.I):
            status = SKIPPED
        found[" > ".join([*parents, title.strip()])] = status
        found.setdefault(title.strip(), status)
        open_tests = [(d, t) for d, t in open_tests if d < indent]
    return found


def vitest_results(report: dict, root: Path) -> dict[tuple[str, str], str]:
    """{(repo path, title): status} from vitest's JSON reporter."""
    found = {}
    for suite in report.get("testResults", []):
        path = Path(suite.get("name", ""))
        try:
            rel = path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            continue
        for test in suite.get("assertionResults", []):
            status = {"passed": PASSED, "skipped": SKIPPED, "pending": SKIPPED, "todo": SKIPPED}.get(
                test.get("status"), FAILED
            )
            title = test.get("title", "")
            found[(rel, test_plan.straight(title))] = status
            joined = " > ".join([*test.get("ancestorTitles", []), title])
            found[(rel, test_plan.straight(joined))] = status
    return found


class Runner:
    """Runs a group of tests in one checkout and reports each one's status."""

    def __init__(self, root: Path, log_dir: Path, label: str, base_ports=False):
        self.root = root
        self.log_dir = log_dir
        self.label = label
        self.base_ports = base_ports
        self.logs: dict[str, str] = {}

    def _log(self, kind: str, output: str) -> None:
        self.logs[kind] = output
        (self.log_dir / f"{self.label}-{kind}.log").write_text(output, encoding="utf-8")

    def _template(self) -> Path:
        """The migrated test database this checkout's runs copy."""
        if self.label == "head":
            return self.root / "backend" / ci_local.TEMPLATE_DB
        return self.log_dir / f"{self.label}-template.sqlite3"

    def django(self, refs: list[test_plan.TestRef]) -> dict[str, str]:
        backend = self.root / "backend"
        bin_dir = ci_local.pipenv_bin("backend")
        if bin_dir is None:
            raise RuntimeError("no backend virtualenv: see ci_local's reason above and docs/agent-ci-hooks.md")
        py = str(bin_dir / "python")
        template = self._template()
        db = self.log_dir / f"{self.label}-test_db.sqlite3"
        output = []
        for step in (["check"], ["migrate"], ["record"]):
            done = _run([py, "ci_test_db.py", *step, str(template)], backend, {"SETUP_TEST_DATA": ""})
            output.append(done.stdout)
            if done.returncode != 0:
                self._log("django", "".join(output))
                raise RuntimeError(f"ci_test_db.py {step[0]} failed in {backend}")
        shutil.copyfile(template, db)
        done = _run(
            [py, "manage.py", "test", "--settings=app.settings_test", "--keepdb", "--noinput", "-v", "2", *[r.label for r in refs]],
            backend,
            {"TEST_DB_NAME": str(db), "SETUP_TEST_DATA": ""},
        )
        db.unlink(missing_ok=True)
        output.append(done.stdout)
        self._log("django", "".join(output))
        results = unittest_results(done.stdout)
        return {r.cited: results.get(r.label, MISSING) for r in refs}

    def unittest(self, refs: list[test_plan.TestRef]) -> dict[str, str]:
        statuses = {}
        for project in sorted({r.project for r in refs}):
            group = [r for r in refs if r.project == project]
            # A side that finds the other's half-installed venv can't import the bot.
            with self._install_lock():
                bin_dir = ci_local.pipenv_bin(project) if project == "bot" else None
            py = str(bin_dir / "python") if bin_dir else sys.executable
            done = _run(
                [py, "-m", "unittest", "-v", *[r.label for r in group]],
                self.root / project,
                {"DISCORD_BOT_TOKEN": "ci-placeholder", "MINMATAR_API_TOKEN": "ci-placeholder"},
            )
            self._log(f"unittest-{project}", done.stdout)
            results = unittest_results(done.stdout)
            statuses.update({r.cited: results.get(r.label, MISSING) for r in group})
        return statuses

    @contextlib.contextmanager
    def _install_lock(self):
        """One install at a time: CI runs the two sides at once, and both use
        this branch's node_modules and browser. Without it the second side
        starts on a half-finished install."""
        with open(self.log_dir / "install.lock", "w", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def node_modules(self, project: str) -> None:
        with self._install_lock():
            source = ROOT / project / "node_modules"
            if not source.exists():
                _run(["npm", "ci", "--no-audit", "--no-fund"], ROOT / project, {"PATH": ci_local.node_path()})
            here = self.root / project / "node_modules"
            if here.exists() or not source.exists():
                return
            # Hard links: a copy in seconds, no download, no extra space.
            _run(["cp", "-al", str(source), str(here)], self.root)

    def vitest(self, refs: list[test_plan.TestRef]) -> dict[str, str]:
        app = self.root / "frontend/app"
        self.node_modules("frontend/app")
        files = sorted({str(self.root / r.path) for r in refs if (self.root / r.path).exists()})
        if not files:
            return {r.cited: MISSING for r in refs}
        report = self.log_dir / f"{self.label}-vitest.json"
        report.unlink(missing_ok=True)
        done = _run(
            ["npm", "run", "test", "--", "--run", *files, "--reporter=json", f"--outputFile={report}"],
            app,
            {"PATH": ci_local.node_path()},
        )
        self._log("vitest", done.stdout)
        try:
            results = vitest_results(json.loads(report.read_text()), self.root)
        except (OSError, ValueError):
            results = {}
        return {r.cited: results.get((r.path, test_plan.straight(r.name)), MISSING) for r in refs}

    def node(self, refs: list[test_plan.TestRef]) -> dict[str, str]:
        self.node_modules("desktop")
        statuses = {}
        for path in sorted({r.path for r in refs}):
            group = [r for r in refs if r.path == path]
            if not (self.root / path).exists():
                statuses.update({r.cited: MISSING for r in group})
                continue
            done = _run(
                ["node", "--test", "--test-reporter=tap", str(self.root / path)],
                self.root / "desktop",
                {"PATH": ci_local.node_path()},
            )
            self._log("node", done.stdout)
            results = tap_results(done.stdout)
            statuses.update({r.cited: results.get(r.name, MISSING) for r in group})
        return statuses

    def e2e(self, refs: list[test_plan.TestRef]) -> dict[str, str]:
        app = ROOT / "frontend/app"  # this branch's harness and specs
        # The harness needs playwright here; the stack runs astro in root.
        self.node_modules("frontend/app")
        report = self.log_dir / f"{self.label}-e2e.json"
        report.unlink(missing_ok=True)
        install = ["npx", "playwright", "install", "chromium"]
        if os.environ.get("CI"):
            install.insert(3, "--with-deps")
        with self._install_lock():
            _run(install, app, {"PATH": ci_local.node_path()})
        ports = ("8095", "4395") if self.base_ports else ("8094", "4394")
        cmd = ["node", "testing/e2e/run.mjs", "--root", str(self.root), "--json", str(report), "--work", str(self.log_dir / f"{self.label}-e2e")]
        cmd += ["--backend-port", ports[0], "--frontend-port", ports[1]]
        for ref in refs:
            cmd += ["--grep", ref.cited]
        env = {"PATH": ci_local.node_path(), "E2E_TEMPLATE_DB": str(self._template())}
        # A worktree has no pipenv virtualenv of its own: use this one's.
        bin_dir = ci_local.pipenv_bin("backend")
        if bin_dir is not None:
            env["E2E_PYTHON"] = str(bin_dir / "python")
        done = _run(cmd, app, env)
        self._log("e2e", done.stdout)
        try:
            results = {test_plan.straight(r["name"]): r["status"] for r in json.loads(report.read_text())["results"]}
        except (OSError, ValueError, KeyError):
            results = {}
        return {
            r.cited: {"passed": PASSED, "skipped": SKIPPED, "failed": FAILED}.get(
                results.get(test_plan.straight(r.cited), ""), MISSING
            )
            for r in refs
        }

    def run(self, refs: list[test_plan.TestRef]) -> dict[str, str]:
        statuses = {}
        for kind in ("django", "unittest", "vitest", "node", "e2e"):
            group = [r for r in refs if r.kind == kind]
            if not group:
                continue
            try:
                statuses.update(getattr(self, kind)(group))
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
                # Keep what the step printed: the cause is in it, not the message.
                self._log(kind, "".join([self.logs.get(kind, ""), f"\n{error}\n"]))
                statuses.update({r.cited: MISSING for r in group})
        return statuses


# --- The base branch --------------------------------------------------------


def base_tree(base: str, state: Path) -> tuple[Path, str]:
    """A worktree at the merge base, with this branch's test files copied in."""
    start = ci_local._git("merge-base", base, "HEAD").strip()  # pylint: disable=protected-access
    tree = state / "base-tree"
    if not (tree / ".git").exists():
        shutil.rmtree(tree, ignore_errors=True)
        ci_local._git("worktree", "add", "--detach", "--force", str(tree), start)  # pylint: disable=protected-access
    else:
        ci_local._git("checkout", "--detach", "--force", start, cwd=tree)  # pylint: disable=protected-access
        # Untracked files from the last run's overlay; ignored ones (node_modules,
        # .test-db) stay.
        ci_local._git("clean", "-fdq", cwd=tree)  # pylint: disable=protected-access
    for path in ci_local.changed_files(base):
        if not TEST_SUPPORT.search(path) or path.endswith(".sqlite3"):
            continue
        source, target = ROOT / path, tree / path
        if source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    return tree, start


# --- Report -----------------------------------------------------------------


def verify(refs, head, base, changed, changes_behaviour) -> tuple[list[str], list[str]]:
    """(rule failures, notices)."""
    errors, notices = [], []
    for ref in refs:
        status = head.get(ref.cited, MISSING)
        if status == SKIPPED and ref.kind == "e2e":
            # The harness skips only what needs the SDE snapshot (not in CI).
            notices.append(f"`{ref.cited}` was skipped here: it needs the SDE snapshot.")
        elif status == SKIPPED:
            errors.append(f"`{ref.cited}` is skipped on this branch, so it shows nothing.")
        elif status != PASSED:
            errors.append(
                f"`{ref.cited}` {'did not run' if status == MISSING else 'fails'} on this branch."
            )
    if base is not None and changes_behaviour:
        new = [r for r in refs if r.path in changed]
        # A test shows the change when it passes here and fails, or doesn't
        # exist, without it. A skip on either side shows nothing.
        shown = [
            r for r in new if head.get(r.cited) == PASSED and base.get(r.cited, MISSING) in (FAILED, MISSING)
        ]
        if not new:
            errors.append("No named test is in a file this pull request adds or changes.")
        elif not shown:
            errors.append(
                "None of the tests this pull request adds or changes fails on the base "
                "branch (they pass or skip there), so none of them shows the change. Make "
                "at least one exercise the new behaviour or reproduce the bug."
            )
    return errors, notices


def table(refs, head, base, changed) -> str:
    lines = ["| Test | This branch | Base branch |", "| --- | --- | --- |"]
    marks = {PASSED: "✅ passes", FAILED: "❌ fails", MISSING: "⚠️ didn't run", SKIPPED: "⚠️ skipped"}
    for ref in refs:
        mark = {PASSED: "passes", FAILED: "fails ✅", MISSING: "not there ✅", SKIPPED: "skipped"}
        base_cell = "not run" if base is None else mark.get(base.get(ref.cited, MISSING))
        if base is not None and ref.path not in changed:
            base_cell = f"{base_cell} (existing test)"
        lines.append(f"| `{ref.cited}` | {marks[head.get(ref.cited, MISSING)]} | {base_cell} |")
    return "\n".join(lines)


def needs_run(body: str | None) -> int:
    """Print run=true when the plan names automated tests (for CI's
    GITHUB_OUTPUT, so a docs-only pull request skips the setup)."""
    section = check_pull_request.sections(body or "").get("test plan") or ""
    run = (
        os.environ.get("PR_DRAFT") != "true"
        and not check_pull_request.ticked(section, test_plan.NO_CHANGE_BOX)
        # Any named test: one that doesn't resolve is reported by the run.
        and any(
            cell.strip() and not test_plan.is_manual(cell)
            for _, cell in test_plan.rows(section)
        )
    )
    print(f"run={'true' if run else 'false'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--body-file")
    parser.add_argument("--head-only", action="store_true", help="skip the base-branch run")
    parser.add_argument(
        "--needs-run",
        action="store_true",
        help="only print run=true|false: whether the plan names tests to run",
    )
    parser.add_argument("--plan-key", action="store_true", help="only print key=<hash of the plan>")
    parser.add_argument("--side", choices=("head", "base"), help="run one side only (with --results-out)")
    parser.add_argument("--results-out", help="where --side writes its results (JSON)")
    parser.add_argument("--decide", nargs=2, metavar=("HEAD_JSON", "BASE_JSON"), help="apply the rules to two sides' results")
    args = parser.parse_args(argv)
    if args.needs_run:
        return needs_run(read_body(args.body_file))
    if args.plan_key:
        print(f"key={plan_key(read_body(args.body_file))}")
        return 0
    if args.side and not args.results_out:
        parser.error("--side needs --results-out")

    if os.environ.get("PR_DRAFT") == "true":
        print("verify_test_plan: draft pull request; verified when it is marked ready.")
        return 0
    body = read_body(args.body_file)
    if body is None:
        print("verify_test_plan: no pull request description yet; nothing to verify.")
        return 0
    section = check_pull_request.sections(body).get("test plan")
    if section is None:
        print("verify_test_plan: the description has no Test plan section (check_pull_request.py reports it).")
        return 1
    if check_pull_request.ticked(section, test_plan.NO_CHANGE_BOX):
        print("verify_test_plan: no behaviour changed; the existing suite covers it.")
        return 0

    refs = []
    for _, cell in test_plan.rows(section):
        ref = test_plan.parse(cell)
        if isinstance(ref, test_plan.TestRef) and ref.automated:
            refs.append(ref)
    if not refs:
        print("verify_test_plan: the plan names no automated test (check_pull_request.py reports it).")
        return 1

    state = ci_local._state_dir()  # pylint: disable=protected-access
    log_dir = state / "verify"
    log_dir.mkdir(parents=True, exist_ok=True)

    if args.decide:
        head = json.loads(Path(args.decide[0]).read_text(encoding="utf-8"))
        base = json.loads(Path(args.decide[1]).read_text(encoding="utf-8"))
        return decide(refs, head, base, set(ci_local.changed_files(args.base)), log_dir)

    if args.side:
        results = run_side(args.side, refs, args.base, state, log_dir)
        Path(args.results_out).write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
        print(f"verify_test_plan: {args.side} results written to {args.results_out}")
        return 0

    changed = set(ci_local.changed_files(args.base))
    head = run_side("head", refs, args.base, state, log_dir)
    base = None if args.head_only else run_side("base", refs, args.base, state, log_dir)
    return decide(refs, head, base, changed, log_dir)


def run_side(side: str, refs, base: str, state: Path, log_dir: Path) -> dict[str, str]:
    """Run the named tests on this branch (head) or the merge base (base)."""
    if side == "head":
        print(f"verify_test_plan: running {len(refs)} tests on this branch")
        return Runner(ROOT, log_dir, "head").run(refs)
    tree, start = base_tree(base, state)
    print(f"verify_test_plan: running them on the base branch ({start[:10]})")
    return Runner(tree, log_dir, "base", base_ports=True).run(refs)


def decide(refs, head, base, changed, log_dir: Path) -> int:
    """Apply the rules, print the table and write the job summary."""
    errors, notices = verify(refs, head, base, changed, True)
    report = table(refs, head, base, changed)
    print(report)
    for notice in notices:
        print(f"::notice::Test plan: {notice}")
    for error in errors:
        print(f"::error::Test plan: {error}")
    if errors:
        print(f"Logs: {log_dir}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("## Test plan\n\n" + report + "\n\n")
            out.write("\n".join(f"- ❌ {e}" for e in errors) or "- ✅ Every named test passes, and the new ones fail without the change.")
            out.write("\n")
    return 1 if errors else 0


def plan_key(body: str | None) -> str:
    """A short hash of what the run depends on in the description: the tests
    the plan names, whether "no behaviour changed" is ticked, and whether the
    pull request is a draft. Other edits leave it the same."""
    section = check_pull_request.sections(body or "").get("test plan") or ""
    parts = [
        f"draft={os.environ.get('PR_DRAFT') == 'true'}",
        f"no_change={check_pull_request.ticked(section, test_plan.NO_CHANGE_BOX)}",
        *sorted(cell.strip() for _, cell in test_plan.rows(section) if cell.strip()),
    ]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]

if __name__ == "__main__":
    sys.exit(main())
