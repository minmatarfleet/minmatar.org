#!/usr/bin/env python3
"""Which CI suites a set of changed files needs: the change map.

One answer for GitHub CI (the `changes` job in pr-check.yml). A suite is
skipped only when no changed file can affect it:

- backend: always. Its tests read files all over the repository: website
  pages, data and contracts (test_links, the manage screens, fleet-role
  data), docs, agent rules and scripts, and test_docs fails when a doc names
  a path that a change anywhere renamed or deleted. So no change is safe to
  skip it for.
- bot: bot/ (its own code, Pipfile and tests).
- voice: voice/ and backend/voice/ (which writes the contract files the
  voice tests read).
- A change to a CI workflow, this map, or any file outside the known areas
  runs every suite.

Pushes to main run everything, whatever changed (see pr-check.yml). The
`CI_SKIP_BY_PATH` repository variable set to `false` turns the skipping off.
`scripts/ci_local.py` reads BACKEND_READS from here.

    python3 scripts/ci_changes.py --base origin/main     # suites, one per line
    python3 scripts/ci_changes.py --github-output --base origin/main

Standard library only.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import subprocess
import sys

# Changes outside backend/ that backend tests read: docs (test_docs), the PR
# template and its checker, agent config, contract and schema files.
BACKEND_READS = (
    "docs/*",
    "*.md",
    ".claude/*",
    ".cursor/*",
    ".github/*",
    "scripts/*",
    "desktop/src/main/*",
    "desktop/test/contracts/*",
    "frontend/app/src/types/generated/openapi.json",
    "frontend/app/src/json/feature_gates.json",
)

# Areas CI knows. A changed file in none of them runs every suite.
KNOWN_AREAS = (
    "backend/*",
    "bot/*",
    "voice/*",
    "frontend/app/*",
    "desktop/*",
    "mobile/*",
    *BACKEND_READS,
)

# Changes to how CI runs: every suite runs, so the change is tested.
RUN_EVERYTHING = (
    ".github/workflows/*",
    "scripts/ci_changes.py",
)

SUITES = ("backend", "bot", "voice")


def matches(path: str, patterns: tuple[str, ...]) -> bool:
    """fnmatch, where `*` also crosses `/`."""
    return any(fnmatch.fnmatch(path, p) for p in patterns)


def suites(changed: list[str]) -> dict[str, bool]:
    """Suite name -> whether the changed files need it."""
    everything = [
        p
        for p in changed
        if matches(p, RUN_EVERYTHING) or not matches(p, KNOWN_AREAS)
    ]
    if everything or not changed:
        # Nothing changed is odd (a merge with no diff): run everything.
        return dict.fromkeys(SUITES, True)
    return {
        "backend": True,
        "bot": any(p.startswith("bot/") for p in changed),
        "voice": any(p.startswith(("voice/", "backend/voice/")) for p in changed),
    }


def changed_files(base: str) -> list[str]:
    merge_base = subprocess.run(
        ["git", "merge-base", base, "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    out = subprocess.run(
        ["git", "diff", "--name-only", merge_base, "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [line for line in out.splitlines() if line]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/main")
    parser.add_argument(
        "--github-output",
        action="store_true",
        help="Write name=true|false lines to $GITHUB_OUTPUT.",
    )
    parser.add_argument(
        "--all", action="store_true", help="Every suite (a push to main)."
    )
    args = parser.parse_args(argv)
    if args.all:
        needed = dict.fromkeys(SUITES, True)
    else:
        needed = suites(changed_files(args.base))
    lines = [f"{name}={'true' if run else 'false'}" for name, run in needed.items()]
    if args.github_output:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
