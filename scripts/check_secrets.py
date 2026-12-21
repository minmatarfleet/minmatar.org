#!/usr/bin/env python3
"""Fail a pull request that adds a secret to the repository.

The repository is public: a secret committed once stays in its history for
anyone who cloned it, so the fix is rotation, not a revert. This check runs
on the lines a pull request adds (`--base origin/main`) and, for an audit,
on every commit (`--history`). It looks for the kinds of secret this project
holds and GitHub's own secret scanning may not know:

- Discord webhook URLs (anyone with one can post to the channel)
- private keys in PEM form (VAPID, SSH, TLS)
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


@dataclass(frozen=True)
class Finding:
    where: str
    rule: str


def scan_line(line: str) -> list[str]:
    """Names of the rules a line matches (empty when it is allowed)."""
    if ALLOW_MARKER in line:
        return []
    return [name for name, pattern in RULES.items() if pattern.search(line)]


def scan_patch(patch: str, label: str = "") -> list[Finding]:
    """Findings in the added lines of a unified diff."""
    findings = []
    path, line_no = "?", 0
    for raw in patch.splitlines():
        if raw.startswith("+++ "):
            path = raw[6:] if raw.startswith("+++ b/") else raw[4:]
            continue
        if raw.startswith("@@"):
            match = re.search(r"\+(\d+)", raw)
            line_no = int(match.group(1)) - 1 if match else 0
            continue
        if raw.startswith("+"):
            line_no += 1
            for rule in scan_line(raw[1:]):
                where = f"{label}{path}:{line_no}"
                findings.append(Finding(where, rule))
        elif not raw.startswith("-"):
            line_no += 1
    return findings


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True
    ).stdout


def scan_base(base: str) -> list[Finding]:
    return scan_patch(git("diff", "--no-color", "-U0", f"{base}...HEAD"))


def scan_history() -> list[Finding]:
    findings = []
    for commit in git("rev-list", "--all").split():
        patch = git("show", "--no-color", "-U0", "--format=", commit)
        findings.extend(scan_patch(patch, label=f"{commit[:12]} "))
    return findings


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
