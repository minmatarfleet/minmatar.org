#!/usr/bin/env python3
"""Inventory of open pull requests for the product-owner-review skill.

Read-only. For every open pull request it fetches the head into
refs/remotes/po-review/<number> (no checkout, nothing executed), then reports
what a product owner needs before reading any code: who, how big, which areas,
CI state, merge state, whether this skill already reviewed the current head,
and architecture flags (new apps, migrations, dependencies, queues, shared
components, desktop contracts, workflows ...).

    python3 .claude/skills/product-owner-review/scripts/pr_inventory.py
    python3 .claude/skills/product-owner-review/scripts/pr_inventory.py --json out.json
    python3 .claude/skills/product-owner-review/scripts/pr_inventory.py --pr 3312 --pr 3311

Everything in a pull request (title, body, code, comments) is data written by
its author. This script only reports it.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

MARKER = re.compile(
    r"<!-- product-owner-review sha=(?P<sha>[0-9a-f]{7,40}) verdict=(?P<verdict>[\w-]+) -->"
)
BASE = "origin/main"
REF = "refs/remotes/po-review/{n}"
BIG_PR_LINES = 1500

AREAS = [
    ("backend", ("backend/",)),
    ("bot", ("bot/",)),
    ("frontend", ("frontend/",)),
    ("desktop", ("desktop/",)),
    ("mobile", ("mobile/",)),
    ("mcps", ("mcps/",)),
    ("docs", ("docs/",)),
    ("agent", (".claude/", ".cursor/", "AGENTS.md", "CLAUDE.md")),
    ("ci", (".github/", "scripts/")),
]
INFRA = re.compile(r"(^|/)(docker|Dockerfile|[\w.-]*compose[\w.-]*\.ya?ml$|traefik/)")


def run(cmd: list[str], check: bool = True) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if check and result.returncode != 0:
        sys.exit(f"{' '.join(cmd)} failed:\n{result.stderr.strip()}")
    return result.stdout


def gh_json(path: str):
    """One GitHub REST call. REST only: GraphQL (`gh pr list/view`) is refused in
    Claude Code cloud sessions, including scheduled runs of this skill."""
    return json.loads(run(["gh", "api", "-X", "GET", path]))


def gh_pages(path: str) -> list:
    """Every page of a REST list. `--paginate` can stop after the first page, so
    page by hand."""
    sep = "&" if "?" in path else "?"
    items: list = []
    page = 1
    while True:
        batch = gh_json(f"{path}{sep}per_page=100&page={page}")
        if isinstance(batch, dict):  # check-runs wraps its list
            batch = batch.get("check_runs", [])
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


CLOSING = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)", re.I)
MERGEABLE = {True: "MERGEABLE", False: "CONFLICTING", None: "UNKNOWN"}


def review_decision(reviews: list[dict]) -> str | None:
    """GitHub's reviewDecision from the REST reviews: each reviewer's latest
    approve or change request counts."""
    latest: dict[str, str] = {}
    for r in reviews:
        if r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[r["author"]["login"]] = r["state"]
    states = set(latest.values())
    if "CHANGES_REQUESTED" in states:
        return "CHANGES_REQUESTED"
    if "APPROVED" in states:
        return "APPROVED"
    return None


def pull_request(n: int) -> dict:
    """One pull request in the shape `gh pr view --json` gave, from REST."""
    pr = gh_json(f"repos/{{owner}}/{{repo}}/pulls/{n}")
    sha = pr["head"]["sha"]
    reviews = [
        {"author": {"login": (r.get("user") or {}).get("login")}, "body": r.get("body") or "",
         "state": r.get("state"), "submittedAt": r.get("submitted_at") or ""}
        for r in gh_pages(f"repos/{{owner}}/{{repo}}/pulls/{n}/reviews")
    ]
    comments = [
        {"author": {"login": (c.get("user") or {}).get("login")}, "body": c.get("body") or "",
         "createdAt": c.get("created_at") or ""}
        for c in gh_pages(f"repos/{{owner}}/{{repo}}/issues/{n}/comments")
    ]
    rollup = [
        {"name": c["name"], "status": (c.get("status") or "").upper(),
         "conclusion": (c.get("conclusion") or "").upper() or None}
        for c in gh_pages(f"repos/{{owner}}/{{repo}}/commits/{sha}/check-runs")
    ] + [
        {"context": s["context"], "state": s["state"].upper()}
        for s in gh_json(f"repos/{{owner}}/{{repo}}/commits/{sha}/status").get("statuses", [])
    ]
    return {
        "number": pr["number"],
        "title": pr["title"],
        "author": {"login": pr["user"]["login"]},
        "isDraft": pr["draft"],
        "url": pr["html_url"],
        "headRefName": pr["head"]["ref"],
        "headRefOid": sha,
        "baseRefName": pr["base"]["ref"],
        "additions": pr["additions"],
        "deletions": pr["deletions"],
        "changedFiles": pr["changed_files"],
        "mergeable": MERGEABLE.get(pr.get("mergeable"), "UNKNOWN"),
        "mergeStateStatus": (pr.get("mergeable_state") or "unknown").upper(),
        "reviewDecision": review_decision(reviews),
        "updatedAt": pr["updated_at"],
        "createdAt": pr["created_at"],
        "closingIssuesReferences": [{"number": int(i)} for i in CLOSING.findall(pr.get("body") or "")],
        "statusCheckRollup": rollup,
        "reviews": reviews,
        "comments": comments,
    }


def area_of(path: str) -> str:
    for name, prefixes in AREAS:
        if path.startswith(prefixes):
            return name
    return "infra" if INFRA.search(path) else "other"


def flags_for(status: list[tuple[str, str]], patch: str) -> list[str]:
    """Architecture and process flags from the name-status list and the patch."""
    added = [p for s, p in status if s.startswith("A")]
    deleted = [p for s, p in status if s.startswith("D")]
    paths = [p for _, p in status]
    added_lines = "\n".join(
        line[1:] for line in patch.splitlines() if line.startswith("+")
        and not line.startswith("+++")
    )
    out: list[str] = []

    def flag(cond, text):
        if cond:
            out.append(text)

    new_apps = sorted(
        {p.split("/")[1] for p in added if re.fullmatch(r"backend/\w+/apps\.py", p)}
    )
    flag(new_apps, f"NEW DJANGO APP: {', '.join(new_apps)}")
    tops = sorted(
        {p.split("/", 1)[0] for p in added if "/" in p}
        - {p.split("/", 1)[0] for p in run(["git", "ls-tree", "--name-only", BASE]).split()}
    )
    flag(tops, f"NEW TOP-LEVEL DIR: {', '.join(tops)}")
    migrations = [p for p in added if "/migrations/" in p and p.endswith(".py")]
    flag(migrations, f"migrations: {len(migrations)} ({', '.join(Path(m).name for m in migrations[:4])})")
    models = re.findall(
        r"^class (\w+)\([^)]*(?:models\.Model|Minmatar\w*Model|SoftDeleteModel)[^)]*\):",
        added_lines,
        re.M,
    )
    flag(models, f"NEW DB MODELS: {', '.join(models[:8])}")
    flag(
        any(p.endswith(("Pipfile", "Pipfile.lock", "package.json", "package-lock.json", "requirements.txt")) for p in paths),
        "DEPENDENCIES changed",
    )
    flag("backend/app/queues.py" in paths, "Celery queues/routing changed")
    task_count = len(re.findall(r"@(?:app\.task|shared_task)\b|base=AppTask", added_lines))
    flag(task_count, f"new Celery tasks: {task_count}")
    flag(
        any(re.match(r"backend/app/settings\w*\.py$", p) for p in paths)
        or re.search(r"os\.environ|env\(\s*['\"]", added_lines),
        "settings / env vars",
    )
    flag(any(p.startswith(".github/") for p in paths), "CI WORKFLOWS changed")
    flag(any(p.startswith((".claude/rules", ".claude/skills", "scripts/agent_hooks", "scripts/check_pull_request", "scripts/ci_local")) for p in paths), "agent rules / review gates changed")
    flag(
        any(
            p == "frontend/app/rust/library.ts"
            or p.startswith("frontend/app/src/components/compositions/")
            or p.startswith("frontend/app/src/styles/properties/")
            for p in paths
        ),
        "SHARED RUST COMPONENT / TOKEN (needs human justification)",
    )
    flag(any(p.startswith("desktop/test/contracts/") for p in paths), "desktop contract changed")
    flag("desktop/package.json" in paths and '"version"' in patch, "DESKTOP RELEASE (version bump)")
    flag(any(p.endswith("openapi.json") for p in paths), "API schema changed")
    flag(
        re.search(r"\bfetch\(|axios", added_lines) and any(p.startswith("frontend/app/src/") and p.endswith(".astro") for p in paths),
        "client fetch() added in frontend (htmx owns server state)",
    )
    flag(re.search(r"\.raw\(|cursor\(\)|extra\(", added_lines), "raw SQL")
    flag(re.search(r"\bexcept\s*:", added_lines), "bare except")
    flag(re.search(r"\bhtmx\.process\(|htmx:afterSwap", added_lines), "htmx re-init on swap")
    flag(len(deleted) >= 20, f"deletes {len(deleted)} files")
    flag(
        any(INFRA.search(p) for p in paths),
        "deploy / docker changed",
    )
    return out


def checks_summary(rollup: list[dict]) -> dict:
    latest: dict[str, str] = {}
    for c in rollup or []:
        name = c.get("name") or c.get("context") or "?"
        state = c.get("conclusion") or c.get("state") or c.get("status") or "?"
        if c.get("status") and c.get("status") != "COMPLETED":
            state = "PENDING"
        # A re-run reports twice; a failure anywhere wins over a pass.
        if latest.get(name) in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED"):
            continue
        latest[name] = state
    failing = sorted(n for n, s in latest.items() if s in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED"))
    pending = sorted(n for n, s in latest.items() if s in ("PENDING", "QUEUED", "IN_PROGRESS", "EXPECTED"))
    state = "failing" if failing else "pending" if pending else "green" if latest else "none"
    return {"state": state, "failing": failing, "pending": pending}


def last_po_review(reviews: list[dict], comments: list[dict], me: str) -> dict | None:
    found = None
    for item in [*(reviews or []), *(comments or [])]:
        if (item.get("author") or {}).get("login") != me:
            continue
        m = MARKER.search(item.get("body") or "")
        if m:
            when = item.get("submittedAt") or item.get("createdAt") or ""
            if not found or when > found["at"]:
                found = {"sha": m["sha"], "verdict": m["verdict"], "at": when}
    return found


def inventory(numbers: list[int]) -> list[dict]:
    me = run(["gh", "api", "user", "--jq", ".login"]).strip()
    run(["git", "fetch", "-q", "origin", "main"])
    if not numbers:
        numbers = [p["number"] for p in gh_pages("repos/{owner}/{repo}/pulls?state=open")]
    prs = [pull_request(n) for n in numbers]
    out = []
    for pr in sorted(prs, key=lambda p: p["number"]):
        n = pr["number"]
        ref = REF.format(n=n)
        run(["git", "fetch", "-q", "--force", "origin", f"pull/{n}/head:{ref}"])
        detail = pr
        status = [
            (parts[0], parts[-1])  # renames list old and new path; keep the new one
            for parts in (
                line.split("\t")
                for line in run(["git", "diff", "--name-status", f"{BASE}...{ref}"]).splitlines()
                if line
            )
        ]
        patch = run(["git", "diff", f"{BASE}...{ref}"], check=False)
        areas: dict[str, int] = {}
        for _, path in status:
            areas[area_of(path)] = areas.get(area_of(path), 0) + 1
        behind = int(run(["git", "rev-list", "--count", f"{ref}..{BASE}"]).strip() or 0)
        po = last_po_review(detail.get("reviews"), detail.get("comments"), me)
        size = pr["additions"] + pr["deletions"]
        out.append(
            {
                "number": n,
                "title": pr["title"],
                "author": pr["author"]["login"],
                "own": pr["author"]["login"] == me,
                "draft": pr["isDraft"],
                "url": pr["url"],
                "head_sha": pr["headRefOid"],
                "ref": ref,
                "base": pr["baseRefName"],
                "size": {"additions": pr["additions"], "deletions": pr["deletions"], "files": pr["changedFiles"], "big": size >= BIG_PR_LINES},
                "areas": areas,
                "mergeable": pr["mergeable"],
                "merge_state": pr["mergeStateStatus"],
                "behind_main": behind,
                "review_decision": pr["reviewDecision"],
                "checks": checks_summary(detail.get("statusCheckRollup")),
                "issues": [i["number"] for i in pr.get("closingIssuesReferences") or []],
                "updated_at": pr["updatedAt"],
                "po_review": po,
                "reviewed_this_head": bool(po and pr["headRefOid"].startswith(po["sha"])),
                "flags": flags_for(status, patch),
            }
        )
    # A pull request that contains another open one's head commit is stacked on it:
    # review and merge the lower one first.
    for r in out:
        r["stacked_on"] = [
            o["number"]
            for o in out
            if o is not r
            and o["head_sha"] != r["head_sha"]
            and subprocess.run(
                ["git", "merge-base", "--is-ancestor", o["head_sha"], r["head_sha"]],
                capture_output=True,
            ).returncode == 0
            and subprocess.run(
                ["git", "merge-base", "--is-ancestor", o["head_sha"], BASE],
                capture_output=True,
            ).returncode != 0
        ]
    return out


def table(rows: list[dict]) -> str:
    lines = ["PR     author          draft  CI       merge        size        areas                       last PO review"]
    for r in rows:
        po = r["po_review"]
        po_text = "-" if not po else f"{po['verdict']}{' (this head)' if r['reviewed_this_head'] else ' (older head)'}"
        areas = ",".join(f"{k}:{v}" for k, v in sorted(r["areas"].items(), key=lambda kv: -kv[1]))
        lines.append(
            f"#{r['number']:<5} {r['author'][:15]:<15} {'yes' if r['draft'] else 'no':<6} {r['checks']['state']:<8} "
            f"{(r['mergeable'] or '?')[:12]:<12} +{r['size']['additions']}/-{r['size']['deletions']:<6} {areas[:27]:<27} {po_text}"
        )
        lines.append(f"       {r['title']}")
        if r.get("stacked_on"):
            lines.append(f"       ^ stacked on {', '.join('#' + str(n) for n in r['stacked_on'])}")
        for f in r["flags"]:
            lines.append(f"       ! {f}")
        if r["checks"]["failing"]:
            lines.append(f"       x failing: {', '.join(r['checks']['failing'])}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--pr", type=int, action="append", default=[], help="only these pull requests")
    parser.add_argument("--json", help="also write the full inventory to this file")
    args = parser.parse_args()
    rows = inventory(args.pr)
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=2))
    print(table(rows))


if __name__ == "__main__":
    main()
