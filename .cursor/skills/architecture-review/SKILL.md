---
name: architecture-review
description: >-
  Architecture review for designs and pull requests that add a Celery task or
  schedule, call ESI, Discord or zKillboard, add a model, migration, cache key
  or backend app, or change a desktop-facing endpoint. Checks the change reuses
  the patterns in docs/architecture/patterns.md (a new one needs a person's
  justification), fits production scale, stays inside ESI and platform limits
  (docs/architecture/external-limits.md), and keeps docs current. Run it on a
  plan before building and on the final diff before opening a pull request;
  paste its Result block into the pull request's "Architecture review"
  section. Use when asked for an architecture review, a design review, whether
  something will scale or hit ESI limits, or to fill in the PR template's
  architecture review.
---

# Architecture review

`backend-review` and `frontend-review` check that the code is right. This one checks that the design fits the
whole platform: that it uses the mechanisms we already have, that it still works at production size, and that it
stays inside the limits other systems put on us. It runs twice:

1. **On the plan**, before building, when the design is cheap to change. Write the result into the plan doc under
   an "Architecture" heading.
2. **On the final diff**, before opening the pull request. The pull request template's "Architecture review"
   section asks for its Result block, and `scripts/check_pull_request.py` fails a pull request that needs one
   without it.

Sources of truth: `docs/architecture/patterns.md` (what to reuse), `docs/architecture/external-limits.md` (the
limits), the other docs under `docs/architecture/`, and `.claude/rules/`. This skill is the checklist; when they
disagree, the documents win, and fix this skill.

**Review it fresh.** When you wrote the change, run this review in a subagent given only the diff (or the plan) and
this skill, not your reasoning about it, so the review isn't anchored on the author's view.

## 1. Does it apply?

```bash
git fetch origin main
git diff --stat origin/main...HEAD
```

It applies when the change does any of these. `scripts/check_pull_request.py` detects most of them from the diff's paths,
new files and added lines (`architecture_triggers`); judge the rest yourself:

- adds or changes a Celery task, a beat entry, a queue or a worker service
- calls ESI, Discord, zKillboard or another external service
- adds a migration, a cache key or rollup, or a backend app
- changes an endpoint the desktop app calls, or a contract file

If none apply, tick "No architecture-relevant changes" and stop.

## 2. Patterns: reused or new?

List every mechanism the change introduces: how work is scheduled and queued, how it calls out, how it caches,
locks, stores, authorizes and renders. For each, find its row in `docs/architecture/patterns.md`.

- **Matches a row:** check it is used the way the row's doc says (the doc wins over a neighbour's code).
- **Hand-rolls what a row covers** (a `cache.add` lock instead of `exclusive=`, bare `requests` to ESI, an
  all-characters loop instead of a character sync section, Alpine `fetch()`): a finding. Fix it to use the pattern.
- **Genuinely new** (no row covers it, and other features will copy it): it needs a person's justification.
  **Never write it yourself.** Ask the person why the existing patterns couldn't be used, and record their words
  and GitHub handle in the "Architecture review" section. The same pull request adds the row to `patterns.md` and
  documents the pattern. Without the justification the pull request isn't ready: say so.

A tool that lets a pilot's assistant change something follows `docs/architecture/assistant-actions.md`. Check its starting mode against
`docs/operations/reversibility.md`, who approves it, and that it saves through the website's own function.

## 3. Production scale

Answer with numbers, not adjectives. Dev data hides the cost.

- **Rows:** how many rows does each new query read, today and in a year? Get counts from production with the
  `debug-production-readonly-db` skill. Name the index each new filter or join uses.
- **Requests:** does a request do work proportional to history (months of fleets, killmails, market rows)? Then
  it belongs in a cached rollup (`docs/architecture/cached-aggregates.md`). No N+1 in loops or serializers;
  lists are bounded.
- **Tasks:** runs per hour (beat interval × fan-out), seconds per run, and which queue. Divide by that queue's
  replicas × concurrency in `docker-compose-prod.yml`: does it fit between runs, and what waits behind it?
- **Memory:** does a task load a whole table? Iterate or chunk instead.
- **Deploy:** does each migration work with the code already running, and does a data migration finish in
  reasonable time on the production table (`docs/architecture/deploys.md`)?

## 4. External limits

For every external call the change adds, do the arithmetic in `docs/architecture/external-limits.md`:

- **ESI:** which group, and its tokens per 15 minutes. Calls per run × characters × runs per 15 minutes, against
  the group's bucket. Expected 4xx per minute (deleted structures, lost roles, expired tokens) against the
  app-wide 100. Does it go through the client or `esi_request`, and `esi_budget` when the group is bucketed? Does
  it stop asking for what keeps failing?
- **Discord:** no call in a web request; DMs through `notify_user` or the outbox, paced (about one DM a second
  cluster-wide); post once, don't edit in a loop. How long does the largest fan-out take?
- **zKillboard:** the feed's User-Agent, one request at a time with a sleep, never from a request.
- **Desktop:** changes to desktop-facing endpoints are additive; contract files regenerated on purpose
  (`.claude/rules/desktop-release.md`).

A number you can't get is an open finding, not a pass.

## 5. Documentation

- The docs that describe what changed are updated in the same pull request: the feature's doc, the
  `docs/architecture/` doc for any pattern it touched, `patterns.md` for a new pattern, `external-limits.md` for a
  new external call or limit.
- New docs are listed in `docs/README.md` with a status; a plan whose feature shipped is marked historical with a
  header saying what shipped.
- Docs name real paths and commands (`backend/app/tests/test_docs.py` checks them), say why as well as what, and
  describe the code on `main`, not the plan.

## 6. Fix, then report

Fix every finding you can. Anything left open is listed with the reason. Then write the result for the pull
request's "Architecture review" section, in this shape:

```text
Architecture review (architecture-review skill) on <short sha>:
- Patterns: <the patterns.md rows used, one line each; "new: <name>" for a justified new one>
- Scale: <rows, runs per hour, queue and how long it takes, in numbers>
- Limits: <ESI group and budget arithmetic, Discord/zKill pacing, or "no external calls">
- Docs: <docs updated, or why none needed>
- Fixed: <one line per fixed finding, or "nothing found">
- Open: <one line per finding left, with why, or "none">
```

A review with an unjustified new pattern, a schedule that doesn't fit its budget, or a missing number is not
ready to merge: say so in the result rather than ticking the box.
