#!/usr/bin/env python3
"""Check a pull request, then open it (or update its description) over REST.

For agents whose client doesn't run the repository's hooks, such as a cloud
thread in a Claude project, which also can't use `gh pr`. It does what the
hooks in `scripts/agent_hooks.py` do elsewhere, before anything reaches GitHub:

- lints the files the branch changed (black and flake8, the frontend
  convention rules);
- runs `scripts/check_pull_request.py` on the description.

Any problem stops it with exit code 1 and nothing is opened. Push the branch
first; this doesn't push.

    python3 scripts/open_pull_request.py --title "Fix it" --body-file body.md
    python3 scripts/open_pull_request.py --title "Wip" --body-file body.md --draft
    python3 scripts/open_pull_request.py --edit 123 --body-file body.md
    python3 scripts/open_pull_request.py --check-only --body-file body.md

A draft's description isn't checked, as in CI. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_hooks  # noqa: E402  (scripts/ isn't a package)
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
