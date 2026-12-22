"""The "Test plan" section of a pull request description.

The description lists each behaviour and edge case the change has, with the
test that shows it (`docs/testing/verification.md`):

    | Behaviour or edge case | Test |
    | --- | --- |
    | FC sees the hidden roster | `fleets.tests.test_roster.RosterTests.test_fc_sees_hidden` |
    | Empty fleet says so | `frontend/app/testing/pages/roster.test.ts > roster > empty` |
    | Page renders for a member | `frontend/app/testing/e2e/specs/smoke.e2e.mjs > GET /fleets/ as member` |
    | Looks right in the client | manual: screenshot in the summary, EVE client 1080p |

A test is named one of these ways:

- Django: its label, `<app>.tests.<module>.<Class>.<method>` (relative to
  `backend/`), or `backend/<path>.py::<Class>::<method>`.
- bot/ and voice/ unittest: `bot/tests/<module>.py::<Class>::<method>`.
- vitest (frontend/app), node:test (desktop/) and e2e
  (frontend/app/testing/e2e/specs/): `<path> > <title>`, with describe
  blocks joined by ` > ` as well.
- `manual: <what was checked, where>` for what no test can show.

check_pull_request.py checks that each named test exists;
verify_test_plan.py runs them, here and on the base branch. Standard
library only.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
E2E_DIR = "frontend/app/testing/e2e/"
E2E_RUNNER = "frontend/app/testing/e2e/run.mjs"

CHANGES_BOX = "Changes behaviour or fixes a bug"
NO_CHANGE_BOX = "No behaviour changed"
REASON_LABEL = "Why no behaviour changed"
MANUAL = re.compile(r"^manual\s*:\s*(.*)$", re.I | re.S)
TABLE_ROW = re.compile(r"^\s*\|(.+)\|\s*$")
SEPARATOR = re.compile(r"^[\s|:-]+$")
DOTTED = re.compile(r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*){2,}$")

# Paths a test of each kind lives under, most specific first.
JS_KINDS = (
    (E2E_DIR, "e2e"),
    ("frontend/app/", "vitest"),
    ("desktop/", "node"),
)
PY_KINDS = (
    ("backend/", "django"),
    ("bot/", "unittest"),
    ("voice/", "unittest"),
)


@dataclass(frozen=True)
class TestRef:
    """One test named in the plan."""

    cited: str  # as written, without backticks
    kind: str  # django, unittest, vitest, node, e2e, manual
    path: str = ""  # repo-relative file
    name: str = ""  # Class.method, or the title (`describe > it`)
    note: str = ""  # a manual row's text

    @property
    def automated(self) -> bool:
        return self.kind != "manual"

    @property
    def label(self) -> str:
        """What the runner is given: a dotted label, or the title."""
        if self.kind == "django":
            module = self.path[len("backend/") : -len(".py")]
            return module.replace("/", ".") + "." + self.name
        if self.kind == "unittest":
            project = self.path.split("/", 1)[0]
            module = self.path[len(project) + 1 : -len(".py")]
            return module.replace("/", ".") + "." + self.name
        return self.name

    @property
    def project(self) -> str:
        """The directory its runner starts in."""
        if self.kind == "django":
            return "backend"
        if self.kind == "unittest":
            return self.path.split("/", 1)[0]
        if self.kind in ("vitest", "e2e"):
            return "frontend/app"
        if self.kind == "node":
            return "desktop"
        return ""


# --- The section ------------------------------------------------------------


def rows(section: str) -> list[tuple[str, str]]:
    """(behaviour, test) for each filled row of the plan's table."""
    found = []
    for line in section.splitlines():
        match = TABLE_ROW.match(line)
        if not match or SEPARATOR.match(match.group(1)):
            continue
        cells = [cell.strip() for cell in match.group(1).split("|")]
        if len(cells) < 2:
            continue
        behaviour, test = cells[0], "|".join(cells[1:]).strip()
        if behaviour.lower().startswith("behaviour or edge case"):
            continue  # the header
        if not behaviour and not test:
            continue  # the template's empty row
        found.append((behaviour, test))
    return found


def _strip(cell: str) -> str:
    cell = cell.strip()
    if cell.startswith("`") and cell.endswith("`") and len(cell) > 1:
        cell = cell[1:-1].strip()
    return cell


def is_manual(cell: str) -> bool:
    return bool(MANUAL.match(_strip(cell)))


def _kind(path: str, kinds) -> str:
    for prefix, kind in kinds:
        if path.startswith(prefix):
            return kind
    return ""


def _django_label(dotted: str, exists) -> TestRef | str:
    """`fleets.tests.test_x.Class.method` -> the file and Class.method."""
    parts = dotted.split(".")
    for split in range(len(parts) - 2, 0, -1):
        path = "backend/" + "/".join(parts[:split]) + ".py"
        if exists(path):
            name = ".".join(parts[split:])
            if name.count(".") != 1:
                return (
                    f"`{dotted}`: name a test method as "
                    "<module>.<Class>.<method>."
                )
            return TestRef(dotted, "django", path, name)
    return f"`{dotted}`: no module backend/{'/'.join(parts[:-2])}.py."


def parse(cell: str, exists=None) -> TestRef | str:
    """A TestRef for a cell of the Test column, or why it can't be read.

    exists(path) -> bool tells whether a repo file exists (the working tree
    by default); it resolves dotted Django labels to their file.
    """
    exists = exists or (lambda path: (ROOT / path).is_file())
    cited = _strip(cell)
    if not cited:
        return "a row has no test: name one, or write `manual: <what>`."
    manual = MANUAL.match(cited)
    if manual:
        return TestRef(cited, "manual", note=manual.group(1).strip())
    if " > " in cited:
        path, _, title = cited.partition(" > ")
        path, title = path.strip(), title.strip()
        kind = _kind(path, JS_KINDS)
        if not kind:
            return (
                f"`{cited}`: `<path> > <title>` is for tests under "
                "frontend/app/ or desktop/."
            )
        return TestRef(cited, kind, path, title)
    if "::" in cited:
        path, *names = [part.strip() for part in cited.split("::")]
        kind = _kind(path, PY_KINDS)
        if not kind or not path.endswith(".py"):
            return (
                f"`{cited}`: `<file>.py::<Class>::<method>` is for tests "
                "under backend/, bot/ or voice/."
            )
        if len(names) != 2:
            return f"`{cited}`: name the test as <file>.py::<Class>::<method>."
        return TestRef(cited, kind, path, ".".join(names))
    if DOTTED.match(cited):
        return _django_label(cited, exists)
    return (
        f"`{cited}` isn't a test name: use a Django label "
        "(app.tests.module.Class.method), <file>.py::<Class>::<method>, "
        "<path> > <title>, or `manual: <what>`."
    )


# --- Does the test exist? ---------------------------------------------------


def python_test_exists(source: str, name: str) -> bool:
    """Whether `Class.method` is defined in this source."""
    class_name, _, method = name.partition(".")
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return any(
                isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                and item.name == method
                for item in node.body
            )
    return False


def straight(text: str) -> str:
    """text with typographic apostrophes (’) made straight ('), so a test
    name cited as an editor or Markdown wrote it matches the source."""
    return text.replace("\u2019", "'")


def _quoted(source: str, text: str) -> bool:
    """Whether text is a string literal in source.

    A title cited with a typographic apostrophe (’, as some editors and
    Markdown write it) matches a straight one in the source, and a quote
    inside the title may be escaped (`'doesn\\'t'`).
    """
    for title in {text, straight(text)}:
        for quote in ("'", '"', "`"):
            escaped = title.replace(quote, "\\" + quote)
            if f"{quote}{title}{quote}" in source or (
                f"{quote}{escaped}{quote}" in source
            ):
                return True
    return False


def js_test_exists(source: str, title: str) -> bool:
    """Whether each part of a `describe > it` title is a quoted string."""
    return all(_quoted(source, part.strip()) for part in title.split(" > "))


def e2e_names(root: Path = ROOT) -> set[str] | None:
    """Every e2e test name (the runner's --list); None without node."""
    # Hooks run without the login shell; use a Node >= 22 when there is one.
    from ci_local import node_path  # pylint: disable=import-outside-toplevel

    try:
        done = subprocess.run(
            ["node", str(root / E2E_RUNNER), "--list"],
            cwd=root / "frontend/app",
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, "PATH": node_path()},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    return {line.strip() for line in done.stdout.splitlines() if line.strip()}


def exists(ref: TestRef, read, e2e: set[str] | None = None) -> bool | None:
    """Whether the test is defined. None when it can't be told (no node).

    read(path) -> the file's text, or None when there is no such file.
    """
    if not ref.automated:
        return True
    if ref.kind == "e2e":
        if e2e is None:
            return None
        return straight(ref.cited) in {straight(name) for name in e2e}
    source = read(ref.path)
    if source is None:
        return False
    if ref.kind in ("django", "unittest"):
        return python_test_exists(source, ref.name)
    return js_test_exists(source, ref.name)
