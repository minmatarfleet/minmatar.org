#!/usr/bin/env python3
"""Check a pull request, then open it (or update its description) over REST.

For agents whose client doesn't run the repository's hooks, such as a cloud
thread in a Claude project, which also can't use `gh pr`. It does what the
hooks in `scripts/agent_hooks.py` do elsewhere, before anything reaches GitHub:

- lints the files the branch changed (black and flake8, the frontend
  convention rules);
- runs `scripts/check_pull_request.py` on the description;
- when those pass and the branch changes the website, runs its unit tests, type
  check and the stories the change can affect in Chromium
  (`scripts/ci_local.py`), the checks that most often failed in CI. A pass is
  remembered for the same files. `--no-tests` skips them.

Any problem stops it with exit code 1 and nothing is opened. Push the branch
first; this doesn't push.

    python3 scripts/open_pull_request.py --title "Fix it" --body-file body.md
    python3 scripts/open_pull_request.py --title "Wip" --body-file body.md --draft
    python3 scripts/open_pull_request.py --edit 123 --body-file body.md
    python3 scripts/open_pull_request.py --check-only --body-file body.md

A draft's description isn't checked, as in CI, and its tests aren't run; --edit
doesn't run them either. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_hooks  # noqa: E402  (scripts/ isn't a package)
import ci_local  # noqa: E402
import issue_claims  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BASE = "main"


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def changed_files() -> list[str]:
    """The files the branch adds or changes."""
    out = _git("diff", "--name-only", "--diff-filter=d", f"origin/{BASE}...HEAD")
    return out.splitlines()


def lint(files: list[str]) -> list[str]:
    """What the post-edit hook would have said about each file."""
    problems = []
    for rel in files:
        path = ROOT / rel
        if not path.exists():
            continue
        before = path.read_bytes()
        message, must_act = agent_hooks.post_edit(str(path))
        if message and must_act:
            problems.append(f"{rel}:\n{message}")
        if path.read_bytes() != before:
            problems.append(f"{rel}: black reformatted it. Commit and push the change.")
    return problems


def check(body: str, draft: bool) -> list[str]:
    problems = lint(changed_files())
    if not draft:
        ok, text = agent_hooks._check_body(ROOT, body)
        if not ok:
            problems.append(
                "The description fails the pull request checklist "
                "(scripts/check_pull_request.py):\n" + text
            )
    return problems


def frontend_checks(files: list[str]) -> list[str]:
    """The website's CI checks, when the branch changes the website."""
    if not any(f.startswith("frontend/app/") for f in files):
        return []
    print("Running the website checks (5 to 9 minutes in a cloud thread; if this is cut off, run it again and it carries on)...", file=sys.stderr)
    done = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/ci_local.py"),
            "--base",
            f"origin/{BASE}",
            "--only",
            ",".join(sorted(ci_local.FRONTEND_CHECKS)),
        ],
        cwd=ROOT,
        # Nothing else is running: a container's quarter of the cores is one.
        env={"CI_LOCAL_WORKERS": str(min(4, os.cpu_count() or 1)), **os.environ},
        capture_output=True,
        text=True,
    )
    if done.returncode == 0:
        return []
    return ["The website checks fail:\n" + (done.stdout + done.stderr).strip()]


def _api(path: str, method: str, payload: dict | None = None) -> dict:
    """One GitHub REST call. Raises CalledProcessError when it is refused."""
    args = ["gh", "api", "-X", method, path]
    if payload is not None:
        args += ["--input", "-"]
    done = subprocess.run(
        args,
        cwd=ROOT,
        input=json.dumps(payload) if payload is not None else None,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--body-file", required=True)
    parser.add_argument("--title", help="needed to open a pull request")
    parser.add_argument("--draft", action="store_true")
    parser.add_argument(
        "--no-tests", action="store_true", help="don't run the website checks"
    )
    what = parser.add_mutually_exclusive_group()
    what.add_argument(
        "--edit", type=int, metavar="N", help="update the description of #N"
    )
    what.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)
    if not (args.edit or args.check_only or args.title):
        parser.error("--title is needed to open a pull request")

    body = Path(args.body_file).read_text(encoding="utf-8")
    pulls = f"repos/{issue_claims.repo_slug(ROOT)}/pulls"
    try:
        draft = args.draft
        if args.edit:
            draft = _api(f"{pulls}/{args.edit}", "GET")["draft"]
        problems = check(body, draft)
        if not (problems or draft or args.edit or args.no_tests):
            problems = frontend_checks(changed_files())
        if problems:
            print("\n\n".join(problems), file=sys.stderr)
            print("\nNothing was sent to GitHub.", file=sys.stderr)
            return 1
        if args.check_only:
            print("Ready to open.")
            return 0
        if args.edit:
            pull = _api(f"{pulls}/{args.edit}", "PATCH", {"body": body})
        else:
            pull = _api(
                pulls,
                "POST",
                {
                    "title": args.title,
                    "head": _git("rev-parse", "--abbrev-ref", "HEAD"),
                    "base": BASE,
                    "body": body,
                    "draft": draft,
                },
            )
    except subprocess.CalledProcessError as error:
        print(f"{' '.join(error.cmd[:5])} failed:\n{error.stderr}", file=sys.stderr)
        return 1
    print(pull["html_url"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
