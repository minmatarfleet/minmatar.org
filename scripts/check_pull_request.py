#!/usr/bin/env python3
"""Check a pull request's description against .github/pull_request_template.md.

The template asks for the quality controls every pull request goes through.
This script reads the description and the files the pull request changes and
fails when a control that applies is missing:

- Issue: every pull request says which issue it closes ("Closes #123") or
  refers to ("Refs #123"), or ticks "No issue for this change" and says why.
- Frontend review: a change under `frontend/app/` needs "Ran the frontend
  review on the final diff" ticked and the frontend-review skill's result.
- Usability review: a change under `frontend/app/src/` (what pilots see)
  needs "Ran the usability review on the final diff" ticked and the
  usability-review skill's result.
- Backend review: a change under `backend/` or `bot/` needs "Ran the backend
  review on the final diff" ticked and the backend-review skill's result.
- Architecture review: a change that adds a Celery task or schedule, a
  migration, an ESI, Discord, zKillboard or other external call, a cache
  write, or changes the desktop contract needs "Ran the architecture review
  on the final diff" ticked and the architecture-review skill's result. A new
  pattern (one `docs/architecture/patterns.md` doesn't list) needs a person's
  justification and who gave it, and its row in `patterns.md`.
- Rust component library: adding to `frontend/app/rust/library.ts`, changing
  a component listed there or a composition, or changing a design token
  (`frontend/app/src/styles/properties/`) needs a box ticked and the
  components named. A new or changed component or token needs a human
  justification and who gave it; a bug fix (no new component, prop,
  variant, token or look) names the bug under "Bug:" instead.
- Test plan: "Changes behaviour or fixes a bug" lists each behaviour and
  edge case with the test that shows it (scripts/test_plan.py says how a
  test is named). Every named test must exist, and at least one must be in
  a file the pull request changes. "No behaviour changed" needs a reason,
  and can't be ticked when the pull request adds a page, partial or
  endpoint. scripts/verify_test_plan.py then runs the tests, here and on
  the base branch.
- Documentation: one of the two boxes ticked. "Updated the docs" needs a doc
  in the diff; "No documented behaviour changed" needs a reason when a doc
  names a file the pull request changes.

`.github/workflows/pull-request.yml` runs it on every pull request (drafts
pass until they are marked ready). Run it locally before opening one:

    python3 scripts/check_pull_request.py --body-file body.md [--base origin/main]

Standard library only. `backend/app/tests/test_pull_request_check.py` tests it.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_plan  # noqa: E402  pylint: disable=wrong-import-position

FRONTEND_PREFIXES = ("frontend/app/",)
# What pilots see: pages, partials, components, copy, styles (#3227).
USABILITY_PREFIXES = ("frontend/app/src/",)
BACKEND_PREFIXES = ("backend/", "bot/")
RUST_LIBRARY = "frontend/app/rust/library.ts"
COMPONENTS = "frontend/app/src/components/"
COMPOSITIONS = "frontend/app/src/components/compositions/"
TOKENS = "frontend/app/src/styles/properties/"
PATTERNS_DOC = "docs/architecture/patterns.md"

# What makes a pull request need the architecture review. Paths first (any
# change to them), then new files, then lines the diff adds to backend code.
ARCHITECTURE_PATHS = {
    "backend/app/settings_celery.py": "beat schedule",
    "backend/app/queues.py": "Celery queues",
    "backend/app/task_base.py": "Celery task base",
    "backend/app/celery.py": "Celery app",
    "docker-compose-prod.yml": "production services",
    "backend/app/cache.py": "cache helpers",
    "backend/eveonline/client.py": "ESI client",
    "backend/eveonline/esi_http.py": "ESI transport",
    "backend/eveonline/esi_budget.py": "ESI budget",
    "backend/discord/client.py": "Discord client",
    "backend/discord/outbox.py": "Discord outbox",
    "backend/notifications/rate_limit.py": "notification pacing",
    "backend/feed/helpers/zkill_client.py": "zKillboard client",
    "backend/feed/helpers/r2z2.py": "zKillboard stream",
    "backend/app/contracts.py": "desktop contract",
    "desktop/src/main/api.js": "desktop API calls",
}
ARCHITECTURE_PATH_PATTERNS = (
    (re.compile(r"^backend/.+/tasks(?:\.py|/[^/]+\.py)$"), "Celery tasks"),
    (re.compile(r"^desktop/test/contracts/.+\.json$"), "desktop contract"),
)
ARCHITECTURE_NEW_FILES = (
    (re.compile(r"^backend/[^/]+/migrations/\d{4}_[^/]+\.py$"), "new migration"),
    (re.compile(r"^backend/[^/]+/apps\.py$"), "new backend app"),
)
ARCHITECTURE_LINES = (
    (re.compile(r"@(?:app\.task|shared_task)\b"), "new Celery task"),
    (
        re.compile(r"\besi_provider\.client\.|\besi_request\(|\bEsiClient\("),
        "ESI call",
    ),
    (
        re.compile(r"\bDiscordClient\(|\.send_dm\(|\boutbox\.queue_"),
        "Discord call",
    ),
    (re.compile(r"\bzkill_get\(|zkillboard\.com"), "zKillboard call"),
    (
        re.compile(r"\brequests\.(?:get|post|put|patch|delete|request)\(|\bhttpx\."),
        "external HTTP call",
    ),
    (
        re.compile(r"\bCachedRollup\(|\bcache_set\(|\bcache\.set\("),
        "cache write",
    ),
)
ARCHITECTURE_CODE = ("backend/", "bot/")
# Where a doc may name a repo path relative to, besides the repo root.
PATH_BASES = (
    "backend/",
    "frontend/app/src/",
    "frontend/app/",
    "desktop/",
    "mobile/",
    "bot/",
)
# Handles that are agents or bots, not the person justifying a Rust change.
AGENT_HANDLES = re.compile(r"(\[bot\]|^claude|^cursor|^copilot|^codex)", re.I)

COMMENT = re.compile(r"<!--.*?-->", re.S)
HEADING = re.compile(r"^##\s+(.+?)\s*$", re.M)
LIBRARY_ENTRY = re.compile(r"'((?:[\w-]+/)+[\w-]+)'")
HANDLE = re.compile(r"@([A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)")
PLACEHOLDER = re.compile(r"<short sha>|<one line per")
# "Closes #12", "fixes owner/repo#12", "Refs https://github.com/o/r/issues/12".
ISSUE_REF = r"(?:[\w.-]+/[\w.-]+)?#\d+|https://github\.com/[\w.-]+/[\w.-]+/issues/\d+"
CLOSES = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+(?:" + ISSUE_REF + ")",
    re.I,
)
REFERS = re.compile(
    r"\b(?:refs?|references|related(?:\s+to)?|part\s+of|see|follow-up\s+to)"
    r"\s*:?\s+(?:" + ISSUE_REF + ")",
    re.I,
)
BARE_ISSUE = re.compile(ISSUE_REF)
MIN_REASON = 10

# Labels in the order they appear, per section, so a field's text runs up to
# the next label.
LABELS = {
    "issue": ["Issue"],
    "frontend review": ["Result"],
    "usability review": ["Result"],
    "backend review": ["Result"],
    "rust component library": [
        "Components / tokens",
        "Bug",
        "Human justification",
        "Justified by",
    ],
    "architecture review": [
        "Result",
        "New pattern",
        "Human justification",
        "Justified by",
    ],
    "test plan": [test_plan.REASON_LABEL],
    "documentation": ["Docs updated, or why none needed"],
}
MIN_JUSTIFICATION = 40
# A new file here is new behaviour: a page, a partial or an endpoint.
NEW_BEHAVIOUR = re.compile(
    r"^(frontend/app/src/pages/.+\.(astro|ts)"
    r"|backend/\w+/(endpoints|routers?)/(?!__init__)\w+\.py"
    r"|backend/\w+/router\.py)$"
)


# --- Description parsing ---------------------------------------------------


def sections(body: str) -> dict[str, str]:
    """{lower-cased `##` heading: its text}, with HTML comments removed."""
    text = COMMENT.sub("", body.replace("\r\n", "\n"))
    found = {}
    matches = list(HEADING.finditer(text))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        found[match.group(1).strip().lower()] = text[match.end() : end]
    return found


def ticked(section: str, phrase: str) -> bool:
    pattern = re.compile(r"^\s*[-*]\s+\[[xX]\]\s+" + re.escape(phrase), re.M | re.I)
    return bool(pattern.search(section))


def field(section: str, label: str, labels: list[str]) -> str:
    """Text after `label:`, up to the next label or checkbox; stripped."""
    start = re.search(r"^\s*" + re.escape(label) + r"\s*:", section, re.M | re.I)
    if not start:
        return ""
    rest = section[start.end() :]
    stops = [
        re.search(r"^\s*" + re.escape(other) + r"\s*:", rest, re.M | re.I)
        for other in labels
        if other != label
    ]
    stops.append(re.search(r"^\s*[-*]\s+\[[ xX]\]", rest, re.M))
    end = min((stop.start() for stop in stops if stop), default=len(rest))
    text = rest[:end]
    # Blockquotes and code fences are fine wrappers; ignore their markers.
    text = re.sub(r"^\s*>\s?", "", text, flags=re.M)
    text = text.replace("```text", "").replace("```", "")
    return text.strip()


# --- What the pull request touches -----------------------------------------


def is_doc(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return (
        (path.startswith("docs/") and path.endswith(".md"))
        or name in ("README.md", "AGENTS.md")
        or path.startswith((".claude/rules/", ".claude/skills/"))
        or (path.startswith("frontend/app/rust/docs/") and name.endswith(".mdx"))
    )


def library_entries(library_ts: str) -> set[str]:
    """Component paths (relative to src/components) listed in library.ts."""
    body = library_ts.split("RUST_LIBRARY", 1)[-1].split("} as const", 1)[0]
    return set(LIBRARY_ENTRY.findall(body))


def rust_changes(changed: list[str], library_ts: list[str]) -> list[str]:
    """Changed files that are shared Rust components, tokens, or the list."""
    entries = set()
    for text in library_ts:
        entries |= library_entries(text)
    shared = {f"{COMPONENTS}{entry}.astro" for entry in entries}
    return sorted(
        path
        for path in changed
        if path == RUST_LIBRARY
        or path in shared
        or (path.startswith(COMPOSITIONS) and path.endswith(".astro"))
        or path.startswith(TOKENS)
    )


def _is_test(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return "/tests/" in path or name.startswith("test_") or name == "tests.py"


def architecture_triggers(
    changed: list[str],
    new_files: list[str] | None = None,
    added: dict[str, str] | None = None,
) -> list[str]:
    """Why this diff needs the architecture review: ["path (reason)", ...]."""
    found: dict[str, str] = {}
    for path in changed:
        reason = ARCHITECTURE_PATHS.get(path)
        for pattern, why in ARCHITECTURE_PATH_PATTERNS:
            if not reason and pattern.match(path) and not _is_test(path):
                reason = why
        if reason:
            found.setdefault(path, reason)
    for path in new_files or []:
        for pattern, why in ARCHITECTURE_NEW_FILES:
            if pattern.match(path):
                found.setdefault(path, why)
    for path, text in (added or {}).items():
        if not path.startswith(ARCHITECTURE_CODE) or not path.endswith(".py"):
            continue
        if _is_test(path):
            continue
        for pattern, why in ARCHITECTURE_LINES:
            if pattern.search(text):
                found.setdefault(path, why)
                break
    return [f"{path} ({why})" for path, why in sorted(found.items())]


def added_lines(diff: str) -> dict[str, str]:
    """{path: the lines a unified diff adds to it}."""
    added: dict[str, list[str]] = {}
    path = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            target = line[4:].strip()
            path = target[2:] if target.startswith("b/") else None
        elif path and line.startswith("+"):
            added.setdefault(path, []).append(line[1:])
    return {path: "\n".join(lines) for path, lines in added.items()}


def path_tokens(path: str) -> set[str]:
    """How a doc may name `path`: in full, or relative to a known base."""
    tokens = {path}
    for base in PATH_BASES:
        if path.startswith(base):
            tokens.add(path[len(base) :])
    return {token for token in tokens if "/" in token}


def docs_naming(changed: list[str], docs: dict[str, str]) -> dict[str, list]:
    """{doc path: [changed files it names]} for docs not in the diff."""
    code = [path for path in changed if not is_doc(path)]
    found: dict[str, list] = {}
    for doc, text in docs.items():
        if doc in changed:
            continue
        named = [
            path
            for path in code
            if any(
                f"`{token}`" in text or f"({token})" in text
                for token in path_tokens(path)
            )
        ]
        if named:
            found[doc] = named
    return found


# --- The check -------------------------------------------------------------


def check(
    body: str,
    changed: list[str],
    library_ts: list[str],
    docs: dict[str, str],
    *,
    new_files: list[str] | None = None,
    added: dict[str, str] | None = None,
    read=None,
    e2e: set[str] | None = None,
) -> tuple[list[str], list[str]]:
    """Return (errors, notices) for this description and diff.

    new_files: the files the pull request adds; added: the lines it adds to
    architecture code, by path. read(path) -> the text of a file
    at the pull request's head, or None; e2e: the e2e test names.
    """
    errors: list[str] = []
    notices: list[str] = []
    found = sections(body)

    for heading in LABELS:
        if heading not in found:
            errors.append(
                f'The description has no "## {heading.title()}" section. '
                "Start from .github/pull_request_template.md."
            )
    if errors:
        return errors, notices

    _issue(errors, found["issue"])
    _review(
        errors,
        found["frontend review"],
        area="frontend",
        touched=[p for p in changed if p.startswith(FRONTEND_PREFIXES)],
        none_box="No website changes",
        ran_box="Ran the frontend review on the final diff",
        skill=".claude/skills/frontend-review/SKILL.md",
    )
    _review(
        errors,
        found["usability review"],
        area="usability",
        touched=[p for p in changed if p.startswith(USABILITY_PREFIXES)],
        none_box="No changes under frontend/app/src/",
        ran_box="Ran the usability review on the final diff",
        skill=".claude/skills/usability-review/SKILL.md",
    )
    _review(
        errors,
        found["backend review"],
        area="backend",
        touched=[p for p in changed if p.startswith(BACKEND_PREFIXES)],
        none_box="No backend changes",
        ran_box="Ran the backend review on the final diff",
        skill=".claude/skills/backend-review/SKILL.md",
    )
    _rust(errors, found["rust component library"], changed, library_ts)
    _architecture(
        errors,
        found["architecture review"],
        changed,
        architecture_triggers(changed, new_files, added),
    )
    _test_plan(
        errors,
        notices,
        found["test plan"],
        changed,
        new_files or [],
        read or _read_head,
        e2e,
    )
    _docs(errors, notices, found["documentation"], changed, docs)
    _mcp_page(errors, found["documentation"], changed)
    return errors, notices


# The pilot MCP (its tools, who gets them, how apps sign in) and the public
# page that explains it. A change to the first goes with the second.
MCP_SOURCE = re.compile(
    r"^(backend/agent_access/(?!tests/|migrations/|management/).+\.(py|html)"
    r"|frontend/app/testing/contracts/agent_pilot_tools\.json)$"
)
MCP_PAGE = ("frontend/app/src/pages/mcp/", "frontend/app/src/data/mcp/")


def _mcp_page(errors, section, changed):
    source = [path for path in changed if MCP_SOURCE.match(path)]
    if not source or any(path.startswith(MCP_PAGE) for path in changed):
        return
    reason = field(section, "Docs updated, or why none needed", LABELS["documentation"])
    if "/mcp/" in reason:
        return
    errors.append(
        f"MCP page: this pull request changes the MCP ({', '.join(source[:3])}) "
        "but not the /mcp/ page that explains it to pilots. Change the page "
        "(frontend/app/src/data/mcp/ or src/pages/mcp/; its copy is the mcp.* "
        "strings in src/i18n/ui.ts, which this check can't tell apart from "
        'other strings), or say under "Docs updated, or why none needed:" '
        "why /mcp/ is still right, naming /mcp/."
    )


def _read_head(path: str) -> str | None:
    try:
        return (ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _test_plan(errors, notices, section, changed, added, read, e2e):
    changes = ticked(section, test_plan.CHANGES_BOX)
    unchanged = ticked(section, test_plan.NO_CHANGE_BOX)
    if changes == unchanged:
        errors.append(
            f'Test plan: tick exactly one of "{test_plan.CHANGES_BOX}" and '
            f'"{test_plan.NO_CHANGE_BOX}".'
        )
        return
    if unchanged:
        reason = field(section, test_plan.REASON_LABEL, LABELS["test plan"])
        if len(reason) < MIN_REASON:
            errors.append(
                f'Test plan: say under "{test_plan.REASON_LABEL}:" what the '
                "pull request changes instead (a refactor the existing "
                "tests cover, docs, tooling)."
            )
        new = [path for path in added if NEW_BEHAVIOUR.match(path)]
        if new:
            errors.append(
                f'Test plan: "{test_plan.NO_CHANGE_BOX}" is ticked, but the '
                f"pull request adds {', '.join(new[:3])}: a new page, "
                "partial or endpoint is new behaviour. List its tests."
            )
        return

    table = test_plan.rows(section)
    if not table:
        errors.append(
            "Test plan: list each behaviour and edge case with the test "
            "that shows it, one table row each (docs/testing/verification.md)."
        )
        return
    in_diff, unknown = [], []
    for behaviour, cell in table:
        ref = test_plan.parse(cell, exists=lambda p: read(p) is not None)
        if isinstance(ref, str):
            errors.append(f"Test plan: {ref}")
            continue
        if not behaviour:
            errors.append(
                f"Test plan: say which behaviour `{ref.cited}` shows."
            )
        if not ref.automated:
            if len(ref.note) < MIN_REASON:
                errors.append(
                    "Test plan: a manual row says what was checked and "
                    f"where (`{ref.cited}`)."
                )
            continue
        found = test_plan.exists(ref, read, e2e)
        if found is None:
            unknown.append(ref.cited)
        elif not found:
            errors.append(
                f"Test plan: `{ref.cited}` doesn't exist ({ref.kind} test "
                f"in {ref.path or test_plan.E2E_DIR})."
            )
        if ref.path in changed:
            in_diff.append(ref)
    if unknown:
        notices.append(
            "Test plan: couldn't list the e2e tests (node), so these weren't "
            "checked here: " + ", ".join(unknown)
        )
    if not in_diff and not any(
        error.startswith("Test plan:") for error in errors
    ):
        errors.append(
            "Test plan: name at least one test that this pull request adds "
            "or changes. A behaviour change without a new test isn't shown "
            "to work."
        )


def _issue(errors, section):
    text = field(section, "Issue", LABELS["issue"])
    no_issue = ticked(section, "No issue for this change")
    linked = CLOSES.search(text) or REFERS.search(text)
    if no_issue and CLOSES.search(text):
        errors.append(
            'Issue: "No issue for this change" is ticked, but the "Issue:" '
            "line closes one. Untick the box or drop the Closes line."
        )
    elif no_issue:
        if len(text) < MIN_REASON:
            errors.append(
                'Issue: say why there is no issue on the "Issue:" line (a '
                "Sentry fix, a help ticket link, a follow-up to #N)."
            )
    elif not linked:
        hint = (
            " A bare #123 doesn't say which: write Closes or Refs before it."
            if BARE_ISSUE.search(text)
            else ""
        )
        errors.append(
            'Issue: under "Issue:" write "Closes #123" when this pull '
            'request finishes the issue, or "Refs #123" when it is part of '
            'one; or tick "No issue for this change" and say why.' + hint
        )


def _review(errors, section, *, area, touched, none_box, ran_box, skill):
    if not touched:
        return
    sample = ", ".join(touched[:3]) + (" ..." if len(touched) > 3 else "")
    if ticked(section, none_box):
        errors.append(
            f'{area.title()} review: "{none_box}" is ticked, but the pull '
            f"request changes {sample}."
        )
    if not ticked(section, ran_box):
        errors.append(
            f'{area.title()} review: tick "{ran_box}" after running {skill} '
            f"(the pull request changes {sample})."
        )
    result = field(section, "Result", LABELS[f"{area} review"])
    if not result or PLACEHOLDER.search(result):
        errors.append(
            f"{area.title()} review: paste the review's result under " '"Result:".'
        )


RUST_CHANGE_BOX = "This pull request adds or changes a shared component or token"
RUST_BUG_FIX_BOX = "This pull request only fixes a bug in a shared component or token"
MIN_BUG = 15


def _rust(errors, section, changed, library_ts):
    touched = rust_changes(changed, library_ts)
    declared = ticked(section, RUST_CHANGE_BOX)
    bug_fix = ticked(section, RUST_BUG_FIX_BOX)
    if not touched and not declared and not bug_fix:
        return
    labels = LABELS["rust component library"]
    if touched:
        sample = ", ".join(touched[:5]) + (" ..." if len(touched) > 5 else "")
        if ticked(section, "No shared component or token changed"):
            errors.append(
                'Rust: "No shared component or token changed" is ticked, '
                f"but the pull request changes {sample}."
            )
        if not declared and not bug_fix:
            errors.append(
                f'Rust: tick "{RUST_CHANGE_BOX}", or "{RUST_BUG_FIX_BOX}" '
                f"for a bug fix (the pull request changes {sample})."
            )
    if declared and bug_fix:
        errors.append(
            f'Rust: tick either "{RUST_CHANGE_BOX}" or "{RUST_BUG_FIX_BOX}", '
            "not both."
        )
    if not field(section, "Components / tokens", labels):
        errors.append(
            'Rust: name the components or tokens under "Components / tokens:".'
        )
    if bug_fix and not declared:
        if RUST_LIBRARY in touched:
            errors.append(
                f"Rust: a bug fix doesn't change {RUST_LIBRARY}. Adding a "
                f'component is a change: tick "{RUST_CHANGE_BOX}".'
            )
        if len(field(section, "Bug", labels)) < MIN_BUG:
            errors.append(
                'Rust: link the issue or say what was broken under "Bug:".'
            )
        return
    _justified(
        errors,
        section,
        labels,
        area="Rust",
        what="adding or changing a shared component or token",
        why="why the existing library could not be used as is",
    )


def _justified(errors, section, labels, *, area, what, why):
    """A person's words under "Human justification:" and their handle."""
    justification = field(section, "Human justification", labels)
    if len(justification) < MIN_JUSTIFICATION:
        errors.append(
            f"{area}: a person must justify {what} under "
            f'"Human justification:" ({why}). An agent records their '
            "words; it never writes them."
        )
    handle = HANDLE.search(field(section, "Justified by", labels))
    if not handle:
        errors.append(
            f'{area}: put the GitHub handle of the person who justified it after "Justified by: @".'
        )
    elif AGENT_HANDLES.search(handle.group(1)):
        errors.append(
            f"{area}: @{handle.group(1)} is an agent or bot; the justification must come from a person."
        )


def _architecture(errors, section, changed, triggers):
    new_pattern = ticked(section, "This pull request adds a new pattern")
    if triggers:
        _review(
            errors,
            section,
            area="architecture",
            touched=triggers,
            none_box="No architecture-relevant changes",
            ran_box="Ran the architecture review on the final diff",
            skill=".claude/skills/architecture-review/SKILL.md",
        )
    if not new_pattern:
        return
    labels = LABELS["architecture review"]
    if not field(section, "New pattern", labels):
        errors.append(
            'Architecture: name the new pattern under "New pattern:".'
        )
    _justified(
        errors,
        section,
        labels,
        area="Architecture",
        what="a new pattern",
        why="why the patterns in docs/architecture/patterns.md could not be used",
    )
    if PATTERNS_DOC not in changed:
        errors.append(
            f"Architecture: add the new pattern's row to {PATTERNS_DOC} "
            "in this pull request."
        )


def _docs(errors, notices, section, changed, docs):
    updated = ticked(section, "Updated the docs this change affects")
    unchanged = ticked(section, "No documented behaviour changed")
    docs_changed = [path for path in changed if is_doc(path)]
    naming = docs_naming(changed, docs)
    if naming:
        listed = "; ".join(
            f"{doc} names {', '.join(paths[:3])}"
            for doc, paths in sorted(naming.items())[:10]
        )
        notices.append(f"Docs that name files this pull request changes: {listed}")
    if updated == unchanged:
        errors.append(
            'Documentation: tick exactly one of "Updated the docs this change '
            'affects" and "No documented behaviour changed".'
        )
        return
    reason = field(section, "Docs updated, or why none needed", LABELS["documentation"])
    if updated and not docs_changed:
        errors.append(
            'Documentation: "Updated the docs this change affects" is '
            "ticked, but no doc is in the diff (docs/, READMEs, "
            ".claude/rules, .claude/skills)."
        )
    if unchanged and naming and not docs_changed and not reason:
        errors.append(
            "Documentation: these docs name files the pull request changes: "
            f"{', '.join(sorted(naming)[:10])}. Update them, or say under "
            '"Docs updated, or why none needed:" why they are still right.'
        )


# --- Command line ----------------------------------------------------------


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout


def _changed_files(base: str) -> list[str]:
    return [
        line
        for line in _git("diff", "--name-only", f"{base}...HEAD").splitlines()
        if line
    ]


def _new_files(base: str) -> list[str]:
    return [
        line
        for line in _git(
            "diff", "--name-only", "--diff-filter=A", f"{base}...HEAD"
        ).splitlines()
        if line
    ]


def _added(base: str) -> dict[str, str]:
    return added_lines(
        _git("diff", "-U0", "--no-color", f"{base}...HEAD", "--", *ARCHITECTURE_CODE)
    )


def _library_versions(base: str) -> list[str]:
    versions = []
    head = ROOT / RUST_LIBRARY
    if head.exists():
        versions.append(head.read_text(encoding="utf-8"))
    try:
        versions.append(_git("show", f"{base}:{RUST_LIBRARY}"))
    except subprocess.CalledProcessError:
        pass
    return versions


def _current_docs() -> dict[str, str]:
    docs = {}
    for path in _git("ls-files", "*.md").splitlines():
        if not is_doc(path) or "/research/" in path or "/archive/" in path:
            continue
        try:
            docs[path] = (ROOT / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    return docs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument(
        "--base",
        default="origin/main",
        help="branch the pull request merges into",
    )
    parser.add_argument("--body-file", help="description file (default: $PR_BODY)")
    args = parser.parse_args(argv)

    if os.environ.get("PR_DRAFT") == "true":
        print(
            "::notice::Draft pull request: the checklist is checked when it is marked ready."
        )
        return 0

    if args.body_file:
        body = Path(args.body_file).read_text(encoding="utf-8")
    else:
        body = os.environ.get("PR_BODY", "")

    errors, notices = check(
        body,
        _changed_files(args.base),
        _library_versions(args.base),
        _current_docs(),
        new_files=_new_files(args.base),
        added=_added(args.base),
        e2e=test_plan.e2e_names(ROOT),
    )

    for notice in notices:
        print(f"::notice::{notice}")
    for error in errors:
        print(f"::error::{error}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("## Pull request checklist\n\n")
            out.write(
                "\n".join(f"- ❌ {e}" for e in errors)
                or "- ✅ All controls that apply are filled in."
            )
            out.write("\n")
            if notices:
                out.write("\n" + "\n".join(f"- ℹ️ {n}" for n in notices) + "\n")
    if errors:
        print(
            f"\n{len(errors)} checklist item(s) to fix in the pull request description."
        )
        return 1
    print("Pull request checklist: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
