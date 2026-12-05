---
name: verify-feature
description: >-
  Write the tests that show a change works and find the edge cases it misses,
  from the spec rather than the code. Use before opening a pull request that
  changes behaviour: to write the pull request's Test plan, to add the tests
  it names, and to run a fresh agent that tries to break the feature with
  tests. Also use when asked to verify a feature, test edge cases, write a
  regression test for a bug or Sentry issue, or fill in the Test plan.
---

# Verify a feature

The process is in `docs/testing/verification.md`; the e2e harness in `docs/testing/e2e.md`. This skill is the
order to do it in.

## 1. Write the plan before the code

From the issue, wireframe or help ticket (not from the diff), list what must be true when the change is done, one
line each, then the edge cases that could break it:

- who: signed out, a pilot with no character, a member, another corporation's pilot, the owner, a superuser;
- data: none, one, many, a deleted or soft-deleted row, `None`, alts of one person, duplicates from ESI or zKill;
- time: EVE time (UTC), week and month boundaries, a fleet that started or ended a second ago;
- repeats: a double click, a retried Celery task, two workers at once;
- the page: 390px, a partial that fails (`ErrorRefetch`), an empty state (`EmptyState`).

Put it in the pull request's Test plan table with the test for each line. Pick the cheapest runner that shows it:
a Django test for API rules and data, vitest for helpers, an e2e spec (`frontend/app/testing/e2e/specs/`) for what
only the browser shows (a page renders, a click swaps a partial), `manual:` only for what nothing can run (the EVE
client).

## 2. Bug fixes: reproduce first

Write the test that reproduces the report (the Sentry stack trace, the ticket's steps) and run it on the unfixed code:
it must fail for the reported reason. Then fix. `scripts/verify_test_plan.py` checks this on the base branch.

## 3. An independent pass for edge cases

The agent that wrote the code tends to test what it built. Start a fresh agent (the Agent tool, `model: "sonnet"`) and
give it the spec and the test plan, **not** the implementation or your summary of it:

> Here is what <feature> must do: <the issue / wireframe text>. Here is the test plan: <the table>. The code is on this
> branch, but read only the tests next to it and the public interface (endpoint paths and schemas, page routes), not
> the implementation. Write tests that try to break it: the edge cases above that the plan doesn't cover, in the same
> files and style as the existing tests. Run them (`pipenv run python manage.py test <label>
> --settings=app.settings_test`, `npm run test -- --run <file>`, `node testing/e2e/run.mjs --file <spec>`). Report
> each test you wrote and whether it passes. Don't change code outside test files.

For each failing test it reports: a real bug gets fixed and the test stays; a wrong expectation gets fixed or dropped
(say why). Add the tests that stay to the Test plan.

## 4. Run it

```bash
python3 scripts/check_pull_request.py --body-file body.md
python3 scripts/verify_test_plan.py --body-file body.md
python3 scripts/ci_local.py
```

`ci_local.py` also fails when fewer than 80% of the changed lines ran in the tests (`scripts/check_diff_coverage.py`).
Cover them with a test, or mark a line no test can reach (`# pragma: no cover`, `/* v8 ignore next */`).

For a new page, add it to `frontend/app/testing/e2e/routes.json` with the status each persona gets, and run
`node testing/e2e/run.mjs --grep 'GET /<page>/ as member'`.
