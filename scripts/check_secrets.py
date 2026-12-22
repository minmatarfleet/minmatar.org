#!/usr/bin/env python3
"""Fail a pull request that adds a secret to the repository.

The repository is public: a secret committed once stays in its history for
anyone who cloned it, so the fix is rotation, not a revert. This check runs
on the lines each commit of a pull request adds (`--base origin/main`) and,
for an audit, on every commit (`--history`). It looks for the kinds of secret this project
holds and GitHub's own secret scanning may not know:

- Discord webhook URLs (anyone with one can post to the channel)
- private keys in PEM form (SSH, TLS, PEM-encoded VAPID keys)
- signed JWTs (a site session token works until the signing key changes)
- Discord bot tokens

It prints the file, line and kind of each finding, never the value. A line
that must hold a lookalike (a test fixture) carries `secret-scan: allow`.

    python3 scripts/check_secrets.py --base origin/main
    python3 scripts/check_secrets.py --history
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass

ALLOW_MARKER = "secret-scan: allow"

RULES: dict[str, re.Pattern[str]] = {
    "Discord webhook URL": re.compile(
        r"https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/"
        r"\d{5,}/[\w-]{30,}"
    ),
    # The header opening a line (a PEM file) or followed by key material (a
    # key in a string); a header named in prose is not a key.
    "private key": re.compile(
        r"(?:^[\s\"'=]*-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"
        r"|-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----(?:\\n|\s)*"
        r"[A-Za-z0-9+/]{40,})"
    ),
    "signed JWT": re.compile(r"\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{20,}"),
    "Discord bot token": re.compile(
        r"\b[MNO][\w-]{23,27}\.[\w-]{6}\.[\w-]{27,40}\b"
    ),
}


HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class Finding:
    where: str
    rule: str


def scan_line(line: str) -> list[str]:
    """Names of the rules a line matches (empty when it is allowed)."""
    if ALLOW_MARKER in line:
        return []
    return [name for name, pattern in RULES.items() if pattern.search(line)]


def _path(header: str) -> str:
    """The new path from a `+++ ` header line."""
    path = header[4:].split("\t", 1)[0].strip('"')
    return path[2:] if path.startswith("b/") else path


def scan_patch(patch: str, label: str = "") -> list[Finding]:
    """Findings in the added lines of a unified diff.

    Hunk headers say how many lines follow, so a content line that starts
    with `+++ ` is still content, not a new file.
    """
    findings = []
    path, line_no, old_left, new_left = "?", 0, 0, 0
    for raw in patch.splitlines():
        if old_left <= 0 and new_left <= 0:
            if raw.startswith("+++ "):
                path = _path(raw)
            hunk = HUNK.match(raw)
            if hunk:
                old_left = int(hunk.group(1) or 1)
                line_no = int(hunk.group(2))
                new_left = int(hunk.group(3) or 1)
            continue
        if raw.startswith("\\"):
            continue
        if raw.startswith("+"):
            for rule in scan_line(raw[1:]):
                findings.append(Finding(f"{label}{path}:{line_no}", rule))
            line_no += 1
            new_left -= 1
        elif raw.startswith("-"):
            old_left -= 1
        else:
            line_no += 1
            old_left -= 1
            new_left -= 1
    return findings


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True
    ).stdout


def scan_commits(revisions: list[str]) -> list[Finding]:
    """Each commit on its own: a secret added and then removed inside a pull
    request is still public in its commits."""
    findings = []
    for commit in git("rev-list", *revisions).split():
        patch = git("show", "--no-color", "-U0", "--format=", commit)
        findings.extend(scan_patch(patch, label=f"{commit[:12]} "))
    return findings


def scan_base(base: str) -> list[Finding]:
    return scan_commits([f"{base}..HEAD"])


def scan_history() -> list[Finding]:
    return scan_commits(["--all"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--base", help="scan lines added since this ref")
    mode.add_argument("--history", action="store_true")
    args = parser.parse_args(argv)
    findings = scan_history() if args.history else scan_base(args.base)
    for finding in findings:
        print(f"::error::{finding.where}: looks like a {finding.rule}")
    if findings:
        print(
            "A secret in a public repository must be rotated, not just "
            "removed: it stays in the history. Put it in Doppler, rotate "
            f"the old one, and mark a harmless lookalike `{ALLOW_MARKER}`.",
            file=sys.stderr,
        )
        return 1
    print("Secret scan: no secrets in the added lines.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
