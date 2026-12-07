## Summary

<!-- What changed and why, for a reviewer who hasn't seen the work. Link the design, wireframe, or help ticket. -->

<!--
The sections below are checked by .github/workflows/pull-request.yml (scripts/check_pull_request.py).
Keep the headings and checkbox wording as they are; tick with [x]. Draft pull requests are checked when they are marked ready.
-->

## Issue

<!--
"Closes #123" when merging this pull request finishes the issue (GitHub closes it on merge).
"Refs #123" when it is part of an issue, or related to one, and the issue stays open. One issue per line.
No issue: tick the box and say why on the Issue line below (a Sentry fix, a help ticket link, a follow-up to #N's review).
-->

- [ ] No issue for this change

Issue:

## Frontend review

<!-- Required when the pull request changes frontend/app/. Run the frontend-review skill (.claude/skills/frontend-review/SKILL.md) on the final diff, fix what it finds, and paste its result. -->

- [ ] No website changes
- [ ] Ran the frontend review on the final diff

Result:

## Usability review

<!-- Required when the pull request changes frontend/app/src/. Run the usability-review skill (.claude/skills/usability-review/SKILL.md) on the final diff: at 390px and desktop, for each screen it changes. Fix what it finds and paste its result. -->

- [ ] No changes under frontend/app/src/
- [ ] Ran the usability review on the final diff

Result:

## Backend review

<!-- Required when the pull request changes backend/ or bot/. Run the backend-review skill (.claude/skills/backend-review/SKILL.md) on the final diff, fix what it finds, and paste its result. -->

- [ ] No backend changes
- [ ] Ran the backend review on the final diff

Result:

## Rust component library

<!--
Required when the pull request adds a component to frontend/app/rust/library.ts, changes a component listed there or a composition,
or changes a design token (frontend/app/src/styles/properties/). Feature blocks don't count.
The justification is written by a person, not an agent: why the existing library could not be used as is, or why the shared component
or token has to change. An agent asks for it and records the person's words.
A bug fix (the component or token does what it already claimed to, with no new component, prop, variant, token or look) needs no
justification: tick the bug-fix box and, on the Bug line, link the issue or say what was broken.
-->

- [ ] No shared component or token changed
- [ ] This pull request adds or changes a shared component or token
- [ ] This pull request only fixes a bug in a shared component or token

Components / tokens:

Bug:

Human justification:

Justified by: @

## Architecture review

<!--
Required when the pull request adds a Celery task or schedule, a migration, a backend app, an ESI, Discord, zKillboard or
other external call, a cache write, or changes the desktop contract. Run the architecture-review skill
(.claude/skills/architecture-review/SKILL.md) on the final diff, fix what it finds, and paste its result.
A new pattern (one docs/architecture/patterns.md doesn't list) is justified by a person, not an agent: why the existing
patterns could not be used. An agent asks for it and records the person's words. The pull request adds its row to patterns.md.
-->

- [ ] No architecture-relevant changes
- [ ] Ran the architecture review on the final diff
- [ ] This pull request adds a new pattern

Result:

New pattern:

Human justification:

Justified by: @

## Documentation

<!-- Docs that describe what this pull request changes change with it: docs/, READMEs, .claude/rules, skills, the docs index (docs/README.md). -->

- [ ] Updated the docs this change affects
- [ ] No documented behaviour changed

Docs updated, or why none needed:

## Test plan

<!--
Each behaviour and edge case this pull request has, and the test that shows it: write the plan before the code.
Edge cases to look for: the refused case (no access, signed out), empty lists, None/null, a deleted or missing row,
alts of one person, time boundaries (EVE time, week and month edges), double clicks and retries, 390px.

Name a test as:
  Django:   fleets.tests.test_roster.RosterTests.test_fc_sees_hidden
  bot/voice: bot/tests/test_x.py::Class::test_method
  vitest, desktop, e2e: frontend/app/testing/pages/roster.test.ts > roster > shows empty state
            frontend/app/testing/e2e/specs/smoke.e2e.mjs > GET /fleets/ as member
  no test can show it: manual: <what you checked, where, link to the screenshot>

CI runs every named test on this branch (they must pass) and on the base branch, where at least one of the tests this
pull request adds or changes must fail: a test that also passes without the change doesn't show it.
docs/testing/verification.md has the rules.
-->

- [ ] Changes behaviour or fixes a bug
- [ ] No behaviour changed

| Behaviour or edge case | Test |
| --- | --- |
|  |  |

Why no behaviour changed:
