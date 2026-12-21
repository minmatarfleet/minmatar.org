# Running Tests

A change that alters behaviour is shown by tests the pull request's Test plan names: they pass on the branch, at
least one fails on the base branch, and the changed lines run in them (`docs/testing/verification.md`, the
`verify-feature` skill). Pages are checked in a browser by the e2e tests (`docs/testing/e2e.md`):
`cd frontend/app && node testing/e2e/run.mjs`.

`python3 scripts/ci_local.py` (repo root) runs the CI checks this branch's changes need: backend lint and tests
(with changed-line coverage), bot, voice service, frontend (with changed-line coverage), desktop, agent config, and the
open pull request's test plan (`--e2e` adds the e2e tests). No hook runs it: GitHub runs CI on every pull request
(`docs/agent-ci-hooks.md`). Before pushing, run the tests for what you changed (the commands below, or `ci_local.py` when the
change is wide); after opening a pull request, watch it (`subscribe_pr_activity` in Claude Code on the web) and fix what CI reports.

Keep test output short: it all goes into the context. `npm run test:agent` (in `frontend/app/`) prints dots and the failures; `ci_local.py --only <check>` prints a line per check and keeps the full log in the git directory: read it only when a check fails. Plain `npx vitest` loads `.env.BUILDONLY` itself (`vitest.config.ts`).

Use Django's test runner with the test settings (SQLite, no external DB):

```bash
pipenv run python manage.py test --settings=app.settings_test
```

A worktree has no virtualenv of its own: `python3 scripts/ci_local.py` builds one with `uv` when pipenv can't and links
it as `backend/.venv`, so `pipenv run` works after its first run (`docs/agent-ci-hooks.md`).

Run from the **backend** directory (`/root/minmatar.org/backend` or project's `backend/`).

- To run a specific app: `pipenv run python manage.py test eveonline --settings=app.settings_test`
- To run a specific test class or method: `pipenv run python manage.py test eveonline.tests.test_models.EvePlayerTestCase --settings=app.settings_test`

Do **not** use `python manage.py test` without `--settings=app.settings_test` unless the environment is configured for a test database (e.g. CI with DB create permissions).

## Speed and isolation

- Add `--parallel auto` to split the run across processes: outside CI the test settings cap it at 4 (one worker per core runs a WSL machine out of memory). Add `--keepdb` with `TEST_DB_NAME=.test-db/test_db.sqlite3` to reuse the migrated schema between runs; the workers' clones are made again each run.
- CI splits the suite into shards (`--shard I/N`) and runs it on every pull request (`docs/agent-ci-hooks.md`, "How CI is split").
- The test settings block all non-loopback network access (`app/test_network_guard.py`). A test that reaches ESI, zKill or Discord fails with `NetworkAccessBlocked`. Seed the eveuniverse rows it needs, mock the client, or gate the production call with `live_esi_allowed()`. Set `ALLOW_NETWORK_IN_TESTS=True` only for a deliberate live run.

## Migration tests

A test that drives `MigrationExecutor` re-renders the whole migration graph and takes seconds. Decorate its class with `@tag("migration")` (`app/tests/test_test_discovery.py` fails otherwise). CI runs these in their own job, and on pull requests only when the PR changes a migration. Run them locally with `--tag migration`.

## CI test database

CI restores the newest cached migrated DB and `--keepdb` applies only new migrations. `backend/ci_test_db.py` discards the cached DB when a migration it holds was renamed or edited, so renumbering a migration after a rebase is safe.
