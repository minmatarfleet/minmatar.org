#!/usr/bin/env python3
"""Write a production env file from its Doppler config.

Doppler is the source of truth for production secrets
(docs/operations/access-and-secrets.md). scripts/deploy.sh calls this for
each env file before it builds, with the read-only service token the host
keeps for that config:

    scripts/env_from_doppler.py /etc/doppler/minmatar-backend.token .env

Exit status:
    0  the file now matches Doppler, or Doppler could not be reached and the
       file on disk was kept (a warning says so; the deploy goes on with it)
    2  Doppler holds a value an env file can't carry safely; nothing was
       written and the deploy stops before anything is replaced

Values are written unquoted, or in single quotes when they hold a double
quote, `#` or a space (both Compose and the frontend build's dotenv read
single-quoted values literally). A value with a single quote, `$`, a
backslash, a newline or leading/trailing spaces is refused: the two parsers
read those differently.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HEADER = (
    "# Generated from Doppler by scripts/env_from_doppler.py on each deploy.\n"
    "# Edit secrets in Doppler, not here: this file is overwritten.\n"
)
KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
UNSAFE = re.compile(r"['$\\\n\r]")
NEEDS_QUOTES = re.compile(r"[\"# \t]")
TIMEOUT_SECONDS = 30


def warn(message: str) -> None:
    print(f"env_from_doppler: {message}", file=sys.stderr)


def download(token: str) -> dict[str, str] | None:
    """The config's secrets, or None when Doppler can't be reached."""
    env = {**os.environ, "DOPPLER_TOKEN": token}
    try:
        result = subprocess.run(
            [
                "doppler",
                "secrets",
                "download",
                "--no-file",
                "--format",
                "json",
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        warn(f"could not run the Doppler CLI ({type(error).__name__})")
        return None
    if result.returncode != 0:
        warn(f"Doppler download failed (exit {result.returncode})")
        return None
    try:
        secrets = json.loads(result.stdout)
    except json.JSONDecodeError:
        warn("Doppler returned something that is not JSON")
        return None
    if not isinstance(secrets, dict):
        warn("Doppler returned something that is not a JSON object")
        return None
    return {
        str(name): str(value)
        for name, value in secrets.items()
        if not str(name).startswith("DOPPLER_")
    }


def problems(secrets: dict[str, str]) -> list[str]:
    """Names (never values) that can't be written to an env file."""
    bad = []
    for name, value in sorted(secrets.items()):
        unsafe = UNSAFE.search(value) or value != value.strip()
        if not KEY.match(name) or unsafe:
            bad.append(name)
    return bad


def quoted(value: str) -> str:
    return f"'{value}'" if NEEDS_QUOTES.search(value) else value


def render(secrets: dict[str, str]) -> str:
    lines = [f"{name}={quoted(secrets[name])}\n" for name in sorted(secrets)]
    return HEADER + "".join(lines)


def write(out: Path, text: str) -> bool:
    """Replace out with text atomically; False when it already matched."""
    if out.exists() and out.read_text() == text:
        return False
    previous = out.with_name(out.name + ".prev")
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=f".{out.name}.")
    try:
        os.fchmod(fd, 0o640)
        with os.fdopen(fd, "w") as handle:
            handle.write(text)
        if out.exists():
            os.replace(out, previous)
            os.chmod(previous, 0o640)
        os.replace(tmp, out)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return True


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 64
    token_file, out = Path(argv[1]), Path(argv[2])
    if not token_file.is_file():
        warn(f"no token at {token_file}; keeping {out} as it is")
        return 0
    token = token_file.read_text().strip()
    if not token:
        warn(f"{token_file} is empty; keeping {out} as it is")
        return 0
    secrets = download(token)
    if secrets is None:
        warn(f"keeping {out} as it is")
        return 0
    if not secrets:
        warn(f"the Doppler config is empty; keeping {out} as it is")
        return 0
    bad = problems(secrets)
    if bad:
        warn(
            "these values can't go in an env file unquoted; fix them in "
            "Doppler: " + ", ".join(bad)
        )
        return 2
    changed = write(out, render(secrets))
    print(f"==> {out}: {'updated from' if changed else 'matches'} Doppler")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
