#!/usr/bin/env python3
"""Fail when the lines a branch changes aren't run by its tests.

Reads coverage reports and the branch's diff, and measures only the lines
the branch adds or changes:

- backend: coverage.py's JSON report (`coverage json`), for backend/ .py
  files the report includes (.coveragerc leaves out tests and migrations).
- website: vitest's istanbul JSON (`coverage-final.json`, v8 provider),
  for frontend/app/src .ts/.mjs files. .astro files are rendered pages;
  the e2e tests cover them, not this check.

A changed line counts when the report says it can run: a statement, not a
comment, blank line or type. The check fails when fewer than --threshold
percent (default 80, or $DIFF_COVERAGE_THRESHOLD) of an area's changed
lines ran. A line that can't be tested is marked in the source:
`# pragma: no cover` (Python) or `/* v8 ignore next */` (TypeScript).

    python3 scripts/check_diff_coverage.py --python backend/coverage.json
    python3 scripts/check_diff_coverage.py \\
        --istanbul frontend/app/coverage/coverage-final.json

scripts/ci_local.py runs it after the backend and website tests, and CI
after its test jobs. Standard library only.
"""

from __future__ import annotations

import argparse
import ast
import configparser
import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
DEFAULT_THRESHOLD = 80.0
PYTHON_OMIT = ("*/migrations/*", "*/tests/*", "*/tests.py", "*/test_*.py")
FRONTEND_SOURCES = ("frontend/app/src/*.ts", "frontend/app/src/*.mjs", "frontend/app/src/*.js")
FRONTEND_OMIT = ("*.d.ts", "frontend/app/src/types/generated/*")


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout


def changed_lines(base: str) -> dict[str, set[int]]:
    """{repo path: line numbers added or changed} against the merge base.

    Includes uncommitted changes, as the tests that wrote the report ran on
    the working tree.
    """
    try:
        start = _git("merge-base", base, "HEAD").strip()
    except subprocess.CalledProcessError:
        start = base
    found: dict[str, set[int]] = {}
    path = None
    for line in _git("diff", "-U0", "--no-color", start).splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
            continue
        hunk = HUNK.match(line)
        if hunk and path:
            first, count = int(hunk.group(1)), int(hunk.group(2) or 1)
            found.setdefault(path, set()).update(range(first, first + count))
    for path in _git("ls-files", "--others", "--exclude-standard").splitlines():
        try:
            count = len((ROOT / path).read_text(encoding="utf-8").splitlines())
        except (OSError, UnicodeDecodeError):
            continue
        found[path] = set(range(1, count + 1))
    return found


def _matches(path: str, patterns) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in patterns)


# --- Reports ----------------------------------------------------------------


def python_lines(report: dict, prefix: str = "backend/") -> dict[str, tuple[set[int], set[int]]]:
    """{repo path: (executable lines, run lines)} from coverage.py JSON."""
    found = {}
    for name, data in report.get("files", {}).items():
        if os.path.isabs(name):
            try:
                path = Path(name).resolve().relative_to(ROOT.resolve()).as_posix()
            except ValueError:
                continue
        elif name.startswith(prefix):
            path = name
        else:
            path = prefix + (name[2:] if name.startswith("./") else name)
        executed = set(data.get("executed_lines", []))
        missing = set(data.get("missing_lines", []))
        found[path] = (executed | missing, executed)
    return found


def istanbul_lines(report: dict, root: Path = ROOT) -> dict[str, tuple[set[int], set[int]]]:
    """{repo path: (executable lines, run lines)} from istanbul JSON."""
    found = {}
    for name, data in report.items():
        try:
            path = Path(data.get("path", name)).resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            continue
        lines, run = set(), set()
        counts = data.get("s", {})
        for key, statement in data.get("statementMap", {}).items():
            line = statement["start"]["line"]
            lines.add(line)
            if counts.get(key, 0) > 0:
                run.add(line)
        found[path] = (lines, run)
    return found


def coveragerc_omit(path: Path = ROOT / "backend/.coveragerc") -> tuple[str, ...]:
    """backend/.coveragerc's [run] omit patterns, as repo paths."""
    parser = configparser.ConfigParser()
    parser.read(path)
    raw = parser.get("run", "omit", fallback="")
    patterns = [line.strip() for line in raw.splitlines() if line.strip()]
    return tuple(
        p if p.startswith("*") else "backend/" + p.removeprefix("./")
        for p in patterns
    )


def python_statements(source: str) -> set[int]:
    """Lines that start a statement (docstrings excluded): what coverage.py
    would count for a module no test imported."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    lines = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt):
            continue
        if (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            continue
        lines.add(node.lineno)
    return lines


# --- The check --------------------------------------------------------------


def measure(changed, coverage, sources, omit, unrun=None):
    """(covered, total, {path: missed lines}, [changed files not in the report]).

    unrun(path) -> executable lines of a changed file the report doesn't
    have, which then count as not run; without it they are only listed.
    """
    covered = total = 0
    missed: dict[str, list[int]] = {}
    unreported = []
    for path, lines in sorted(changed.items()):
        if not _matches(path, sources) or _matches(path, omit) or not (ROOT / path).exists():
            continue
        if path not in coverage:
            if unrun is None:
                unreported.append(path)
                continue
            executable, run = unrun(path), set()
        else:
            executable, run = coverage[path]
        relevant = lines & executable
        hit = relevant & run
        covered += len(hit)
        total += len(relevant)
        if relevant - hit:
            missed[path] = sorted(relevant - hit)
    return covered, total, missed, unreported


def _ranges(lines: list[int]) -> str:
    parts, start, prev = [], None, None
    for line in lines + [None]:
        if start is None:
            start = prev = line
        elif line == prev + 1:
            prev = line
        else:
            parts.append(str(start) if start == prev else f"{start}-{prev}")
            start = prev = line
    return ", ".join(parts)


def report_area(name, result, threshold, unreported_note) -> tuple[bool, list[str]]:
    covered, total, missed, unreported = result
    lines = []
    ok = True
    if total:
        percent = 100.0 * covered / total
        ok = percent >= threshold
        lines.append(
            f"{name}: {covered} of {total} changed lines ran in the tests "
            f"({percent:.0f}%, needs {threshold:.0f}%)."
        )
        for path, numbers in list(missed.items())[:20]:
            lines.append(f"  {path}: lines {_ranges(numbers)}")
    else:
        lines.append(f"{name}: no changed lines to measure.")
    if unreported:
        lines.append(f"  {unreported_note}: {', '.join(unreported[:10])}")
    return ok, lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--python", help="coverage.py JSON report (backend)")
    parser.add_argument("--istanbul", help="vitest coverage-final.json (website)")
    parser.add_argument(
        "--threshold",
        type=float,
        default=float(os.environ.get("DIFF_COVERAGE_THRESHOLD", DEFAULT_THRESHOLD)),
    )
    args = parser.parse_args(argv)
    if not args.python and not args.istanbul:
        parser.error("give --python, --istanbul, or both")

    changed = changed_lines(args.base)
    ok, out = True, []
    if args.python:
        coverage = python_lines(json.loads(Path(args.python).read_text()))
        area_ok, lines = report_area(
            "Backend",
            measure(
                changed,
                coverage,
                ("backend/*.py",),
                PYTHON_OMIT + coveragerc_omit(),
                # A module no test imports ran none of its lines.
                unrun=lambda path: python_statements((ROOT / path).read_text(encoding="utf-8")),
            ),
            args.threshold,
            "not in the coverage report",
        )
        ok &= area_ok
        out += lines
    if args.istanbul:
        coverage = istanbul_lines(json.loads(Path(args.istanbul).read_text()))
        area_ok, lines = report_area(
            "Website",
            measure(changed, coverage, FRONTEND_SOURCES, FRONTEND_OMIT),
            args.threshold,
            "no runtime code, or not in the report",
        )
        ok &= area_ok
        out += lines

    print("\n".join(out))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("## Changed-line coverage\n\n```\n" + "\n".join(out) + "\n```\n")
    if not ok:
        print(
            "\nAdd tests that run these lines, or mark a line no test can reach "
            "with `# pragma: no cover` / `/* v8 ignore next */` "
            "(docs/testing/verification.md)."
        )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
