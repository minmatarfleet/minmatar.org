#!/usr/bin/env python3
"""Show that two CI runs of the same commit ran the same tests.

`ci-parity.yml` runs the pipeline twice on one commit, once as it runs on
pull requests and once in reference mode (every kill switch off: one
backend job, the default coverage core, one e2e test at a time), and this
script compares what the two produced. Any difference fails.

    ci_parity.py tests --left ref.txt --right shard1.txt shard2.txt shard3.txt
    ci_parity.py coverage --left ref/coverage.json --right new/coverage.json
    ci_parity.py e2e --left ref/results.json --right new/results.json
    ci_parity.py shards --discovered discovered.txt --executed s1.txt s2.txt s3.txt
    ci_parity.py e2e-shards --executed s1/results.json s2/results.json

- tests: executed-tests files (`<test id>\\t<result>` per line, written by
  testrunner.Runner with CI_EXECUTED_TESTS). Several files on one side are
  shards: their union is compared, and a test in two shards is an error.
- coverage: the executed lines per file, from coverage.py JSON
  (`coverage json`) or istanbul JSON (vitest's coverage-final.json).
- e2e: run.mjs --json results: the same tests, with the same outcome.
  Several files on one side are shards, as for tests.
- shards: every test discovery found ran in exactly one shard (CI runs this
  on every backend run, in backend-coverage).
- e2e-shards: the same for the e2e shards, whose results each list every
  test the run discovered (CI runs it in e2e-shards).

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

MAX_LISTED = 30


def read_executed(paths: list[str]) -> tuple[dict[str, str], list[str]]:
    """Test id -> result over all files, and ids that appear twice."""
    results: dict[str, str] = {}
    duplicates = []
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            test_id, _, result = line.partition("\t")
            if test_id in results:
                duplicates.append(test_id)
            results[test_id] = result
    return results, duplicates


def compare_results(left: dict[str, str], right: dict[str, str]) -> list[str]:
    problems = []
    missing = sorted(set(left) - set(right))
    extra = sorted(set(right) - set(left))
    changed = sorted(t for t in set(left) & set(right) if left[t] != right[t])
    for label, ids in (
        ("only in the reference run", missing),
        ("only in the new run", extra),
    ):
        if ids:
            problems.append(f"{len(ids)} test(s) {label}:")
            problems += [f"  {t}" for t in ids[:MAX_LISTED]]
    if changed:
        problems.append(f"{len(changed)} test(s) with a different result:")
        problems += [f"  {t}: {left[t]} -> {right[t]}" for t in changed[:MAX_LISTED]]
    return problems


def check_shards(discovered: list[str], executed: list[str]) -> list[str]:
    """The backend's shards, from their discovered- and executed-tests files."""
    expected = {
        line.strip()
        for path in discovered
        for line in Path(path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    ran, duplicates = read_executed(executed)
    return coverage_problems(expected, ran, duplicates)


def coverage_problems(expected: set[str], ran: dict[str, str], duplicates: list[str]) -> list[str]:
    """What keeps shards from having run every expected test exactly once."""
    problems = [f"ran in more than one shard: {t}" for t in duplicates[:MAX_LISTED]]
    missing = sorted(expected - set(ran))
    extra = sorted(set(ran) - expected)
    if missing:
        problems.append(f"{len(missing)} discovered test(s) ran in no shard:")
        problems += [f"  {t}" for t in missing[:MAX_LISTED]]
    if extra:
        problems.append(f"{len(extra)} test(s) ran that discovery did not list:")
        problems += [f"  {t}" for t in extra[:MAX_LISTED]]
    return problems


def executed_lines(data: dict) -> dict[str, set[int]]:
    """File -> executed line numbers, from coverage.py or istanbul JSON."""
    if "files" in data and "totals" in data:
        return {
            path: set(info.get("executed_lines", []))
            for path, info in data["files"].items()
        }
    lines: dict[str, set[int]] = {}
    for path, info in data.items():
        statements = info.get("statementMap", {})
        hits = info.get("s", {})
        lines[path] = {
            statements[key]["start"]["line"]
            for key, count in hits.items()
            if count and key in statements
        }
    return lines


def compare_coverage(left: dict, right: dict) -> list[str]:
    a, b = executed_lines(left), executed_lines(right)
    problems = []
    for path in sorted(set(a) | set(b)):
        only_a = sorted(a.get(path, set()) - b.get(path, set()))
        only_b = sorted(b.get(path, set()) - a.get(path, set()))
        if only_a or only_b:
            problems.append(
                f"{path}: lines run only in the reference run {only_a[:20]}, "
                f"only in the new run {only_b[:20]}"
            )
    return problems[:MAX_LISTED] + (
        [f"... and {len(problems) - MAX_LISTED} more files"]
        if len(problems) > MAX_LISTED
        else []
    )


def e2e_results(paths: list[str]) -> tuple[dict[str, str], list[str], set[str]]:
    """({test: status}, tests in more than one file, tests discovered)."""
    found: dict[str, str] = {}
    duplicates: list[str] = []
    discovered: set[str] = set()
    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        discovered.update(data.get("discovered", []))
        for result in data.get("results", []):
            if result["name"] in found:
                duplicates.append(result["name"])
            found[result["name"]] = result["status"]
    return found, duplicates, discovered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("kind", choices=("tests", "coverage", "e2e", "shards", "e2e-shards"))
    parser.add_argument("--left", nargs="+", help="Reference run.")
    parser.add_argument("--right", nargs="+", help="New run.")
    parser.add_argument("--discovered", nargs="+", help="shards: discovered-tests files.")
    parser.add_argument("--executed", nargs="+", help="shards: executed-tests files; e2e-shards: results.json files.")
    args = parser.parse_args(argv)
    if args.kind == "shards":
        if not args.discovered or not args.executed:
            parser.error("shards needs --discovered and --executed")
    elif args.kind == "e2e-shards":
        if not args.executed:
            parser.error("e2e-shards needs --executed")
    elif not args.left or not args.right:
        parser.error(f"{args.kind} needs --left and --right")

    if args.kind == "shards":
        problems = check_shards(args.discovered, args.executed)
        summary = f"{len(args.executed)} shard(s)"
    elif args.kind == "e2e-shards":
        ran, duplicates, expected = e2e_results(args.executed)
        problems = coverage_problems(expected, ran, duplicates)
        if not expected:
            problems.append("the results list no discovered tests")
        summary = f"{len(ran)} e2e test(s) in {len(args.executed)} shard(s)"
    elif args.kind == "tests":
        left, left_dupes = read_executed(args.left)
        right, right_dupes = read_executed(args.right)
        problems = [f"test in more than one file: {t}" for t in left_dupes + right_dupes]
        problems += compare_results(left, right)
        summary = f"{len(left)} reference test(s), {len(right)} new"
    elif args.kind == "coverage":
        if len(args.left) != 1 or len(args.right) != 1:
            parser.error("coverage compares one file with one file")
        left = json.loads(Path(args.left[0]).read_text(encoding="utf-8"))
        right = json.loads(Path(args.right[0]).read_text(encoding="utf-8"))
        problems = compare_coverage(left, right)
        summary = f"{len(executed_lines(left))} file(s) compared"
    else:
        left, left_dupes, _ = e2e_results(args.left)
        right, right_dupes, _ = e2e_results(args.right)
        problems = [f"test in more than one file: {t}" for t in left_dupes + right_dupes]
        problems += compare_results(left, right)
        summary = f"{len(left)} reference e2e test(s), {len(right)} new"

    if problems:
        print(f"Parity FAILED ({args.kind}, {summary}):")
        print("\n".join(problems))
        return 1
    print(f"Parity OK ({args.kind}, {summary})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
