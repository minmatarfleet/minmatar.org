# Verifying a change

Reviews read code; they don't show it works. Every pull request that changes behaviour shows it with tests that run, and CI checks three things a reviewer can't see by reading:

1. **The test plan names real tests, and they pass.** The pull request lists each behaviour and edge case with the test that shows it.
2. **The new tests fail without the change.** A test that also passes on the base branch doesn't test the change.
3. **The changed lines run in the tests.** At least 80% of the lines a pull request adds or changes run in the backend or website tests.

The end-to-end tests (`docs/testing/e2e.md`) load real pages in Chromium against a seeded backend, so a page that crashes, logs errors or fetches a partial twice fails before review.

## The test plan

The pull request template (`.github/pull_request_template.md`) has a **Test plan** section. Write it before the code, from the issue or wireframe: what must be true when the change is done, and which edge cases could break it.

```markdown
- [x] Changes behaviour or fixes a bug
- [ ] No behaviour changed

| Behaviour or edge case | Test |
| --- | --- |
| FC sees the hidden roster | `fleets.tests.test_roster.RosterTests.test_fc_sees_hidden` |
| A member doesn't | `fleets.tests.test_roster.RosterTests.test_member_refused` |
| Empty fleet says so | `frontend/app/testing/pages/roster.test.ts > roster > shows the empty state` |
| Member opens the fleet page | `frontend/app/testing/e2e/specs/fleets.e2e.mjs > member opens the live fleet` |
| Looks right in the EVE client | manual: in-game browser at 1080p, screenshot in the summary |
```

How a test is named (`scripts/test_plan.py`):

| Runner | Name |
| --- | --- |
| Django (`backend/`) | its label: `<app>.tests.<module>.<Class>.<method>`, or `backend/<path>.py::<Class>::<method>` |
| unittest (`bot/`, `voice/`) | `bot/tests/<module>.py::<Class>::<method>` |
| vitest (`frontend/app/`) | `<path> > <describe> > <it>` |
| node:test (`desktop/`) | `<path> > <describe> > <test>` |
| e2e (`frontend/app/testing/e2e/specs/`) | `<path> > <title>`; `node testing/e2e/run.mjs --list` prints them |
| none can show it | `manual: <what was checked, where>` |

A title is cited as it reads: an apostrophe may be straight (`'`) or typographic (`’`), and an escaped one in the source (`'doesn\'t'`) still matches. A vitest file under `testing/e2e/` is read as an e2e spec, so unit tests of the e2e tooling live in `testing/tooling/`.

Edge cases to look for: the refused case (signed out, no access, another corporation's data), empty lists, `None`/`null`, a deleted or missing row, alts of one person counted once, EVE time and week or month boundaries, a double click or a retried task, 390px. The `backend-review` and `frontend-review` skills list more.

**No behaviour changed** is for refactors the existing tests cover, docs and tooling. It needs a reason, and the check refuses it when the pull request adds a page, partial or endpoint.

### What the checklist check enforces

`scripts/check_pull_request.py` (the **Pull request checklist** workflow) fails when:

- neither or both boxes are ticked;
- a behaviour change has no rows, a row has no behaviour, or a manual row doesn't say what was checked;
- a named test doesn't exist (a Python class and method, a quoted JS title, an e2e name from `run.mjs --list`);
- none of the named tests is in a file the pull request changes.

### What the test plan run enforces

`scripts/verify_test_plan.py` (the **Test plan** workflow, and the agent hooks) runs every named test:

- **on the branch**: each must pass;
- **on the base branch**, in a worktree with the branch's test files copied in (anything under `tests/`, `testing/`, `*test*.py`, `desktop/test/`): at least one of the named tests in files the pull request changes must fail, or not exist there. e2e tests run the branch's harness against the base branch's servers.

It prints a table, also in the workflow summary:

| Test | This branch | Base branch |
| --- | --- | --- |
| `fleets.tests.test_roster.RosterTests.test_fc_sees_hidden` | ✅ passes | fails ✅ |
| `fleets.tests.test_roster.RosterTests.test_member_refused` | ✅ passes | passes (existing test) |

A test that passes on both is fine as an edge case (the refused case often already holds); the rule is that one test shows the change.

In CI the two sides run at the same time, each on its own ports and database (`--side head`, `--side base`), waiting for each other only while npm packages, the bot's virtualenv or the browser install, and `--decide` applies the rules to both results. An edit to the description that keeps the plan (the same named tests, the same boxes, still not a draft: `--plan-key`) on a commit whose plan already passed against the same base commit reuses that pass instead of running again. The `CI_TEST_PLAN_REUSE` repository variable set to `false` turns the reuse off.

Run it yourself:

```bash
python3 scripts/verify_test_plan.py --body-file body.md
```

## Regressions

- **A bug fix starts with a failing test.** Write the test that reproduces the bug (the Sentry stack trace, the help ticket's steps), see it fail, then fix it. The base-branch run proves it: the test fails on `main` and passes on the branch. It stays in the suite as the regression test.
- **The whole suite runs on every pull request** (`.github/workflows/pr-check.yml`, `frontend.yml`, `desktop.yml`), and the e2e smoke matrix on every website or backend change.
- **Nightly**, the e2e tests run on `main` (`.github/workflows/e2e.yml`); a failure opens an issue.
- **Production-sized costs.** An endpoint that lists rows gets an `assertNumQueries` test, so a query in a loop fails before it reaches production data (see `backend-review`).
- **A hang fails the test.** Code that reads text from outside (a pasted log, an uploaded file) is tested inside `time_limit(seconds)` (`backend/app/testing.py`), with input as long as a request body can be. A parser stuck in a loop then fails its test instead of stalling the run.
- **Contracts.** The desktop and API contract files (`.claude/rules/desktop-release.md`, `.claude/rules/api-types.md`) pin what released clients read.

## Changed-line coverage

`scripts/check_diff_coverage.py` reads the coverage reports and the diff, and fails when fewer than 80% (`--threshold`, or `DIFF_COVERAGE_THRESHOLD`) of the changed executable lines ran:

- backend: coverage.py's report from the Django tests (`backend/.coveragerc` decides what is measured; a changed module no test imports counts as not run; the installed copy of a package in `backend/vendor/` counts as its source);
- website: vitest's v8 coverage of `frontend/app/src/**/*.{ts,mjs,js}`. `.astro` files are covered by the e2e tests, not this check.

A line no test can reach is marked in the source: `# pragma: no cover` (Python) or `/* v8 ignore next */` (TypeScript). Use it for the line, not to skip a test.

## Where each check runs

| Stage | What runs | Where |
| --- | --- | --- |
| Before the code | The test plan, from the issue or wireframe | The pull request description; the `verify-feature` skill |
| While coding | The plan's tests, then the code | Locally |
| Edge cases | An independent agent writes tests against the plan, not the code | `verify-feature` skill (`.claude/skills/verify-feature/SKILL.md`) |
| Before pushing (optional) | Lint, the affected tests under coverage, changed-line coverage | `scripts/ci_local.py`, or a narrower test run (`docs/agent-ci-hooks.md`) |
| `gh pr create`, `ready`, `edit --body` | The checklist | The agent hook |
| Pull request | Everything above, the test plan run, the full suites, e2e with screenshots | GitHub Actions; the agent watches the pull request and fixes what fails |
| Nightly | e2e on `main` | `.github/workflows/e2e.yml` |
