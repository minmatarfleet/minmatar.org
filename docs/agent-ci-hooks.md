# Local CI and agent hooks

GitHub CI runs every check on every pull request, and that is the gate: agents push, watch the pull request and fix what fails. `scripts/ci_local.py` runs the same checks locally, but only the ones this branch's changes need, for anyone who wants a faster answer before pushing; no hook runs it, because waiting on it before every push held work up longer than CI did. The hooks keep to checks that take a second or two: the pull request and issue checklists, issue claims and per-file lint.

## `scripts/ci_local.py`

It compares the working tree (committed, uncommitted and untracked files) with `origin/main` and picks checks by path:

| Check | Runs when | What it runs (as CI does) |
| --- | --- | --- |
| `agent-config` | `.claude/` or `.cursor/` changed | `scripts/sync_agent_config.py --check` |
| `backend-lint` | a backend `.py` file changed | black, flake8 and pylint on the changed files (CI lints all of `backend/`) |
| `backend-tests` | anything under `backend/` changed | the tests of the apps the diff changes, the apps that import a changed module, and `app.tests` (`--parallel auto`, migration tests excluded); the whole suite for a change outside an app (settings, Pipfile, test runner) or with `--full-backend`; under coverage, then `scripts/check_diff_coverage.py` (at least 80% of the changed lines ran, `docs/testing/verification.md`); then `--tag migration` when a migration changed. GitHub CI always runs the whole suite. |
| `backend-tests` (`app.tests` only) | docs, READMEs, agent config, `scripts/`, `.github/`, desktop contract files or `openapi.json` changed | the repo-wide tests in `backend/app/tests/` (docs, PR checklist, schema) |
| `bot` | `bot/` changed | flake8 and the bot's unittest suite |
| `voice` | `voice/` changed | flake8 and the voice service's unittest suite (the real-Murmur lab runs in CI only) |
| `frontend-tests`, `frontend-types` | `frontend/app/` changed | `npm run test -- --run` with v8 coverage, then `scripts/check_diff_coverage.py`, and `npm run check`; the type check is skipped when the changes are only Markdown, `public/` files or translation edits that remove no key |
| `desktop` | `desktop/` changed | `npm test` and the version check |
| `rust-browser` | `frontend/app/rust/`, `.storybook/` or `src/components/` changed, or `--rust` | builds Rust and plays the stories the change can affect in Chromium (`frontend/app/rust/related.mjs`); every story with `--rust` or `--all`, as CI does. A failed story is replayed alone once, which CI doesn't do |
| `e2e` | only with `--e2e` | the end-to-end tests (`docs/testing/e2e.md`) against a seeded backend |
| `test-plan` | the branch has a pull request description (`--pr-body <file>`, or the open pull request's from `gh pr view`) and changes code | `scripts/verify_test_plan.py`: every test the plan names passes, and one of the new ones fails on the base branch (`docs/testing/verification.md`); runs after `backend-tests` |

```bash
python3 scripts/ci_local.py
```

```bash
python3 scripts/ci_local.py --list
```

`--all` runs every check, `--only backend-lint,frontend-types` picks some, and `--no-cache` ignores earlier passes. Checks run side by side, so each test runner (Django's `--parallel auto`, vitest) is capped at `CI_LOCAL_WORKERS` processes, by default a quarter of the cores and at most 4: one worker per core in both at once ran a 24-core WSL machine out of memory. Set `DJANGO_TEST_PROCESSES` or `VITEST_MAX_WORKERS` to override one runner. A passing check is remembered for that exact tree, so running it again on the same files is instant. The pass record and each check's full log are kept in the git directory, under ci_local/ (the worktree's own git directory in a worktree). A missing `node_modules` (`npm ci`) is installed on first use, and so is a missing virtualenv: `pipenv sync --dev` first, and when pipenv can't build one (most worktrees and fresh containers have no Python 3.12, the version the `Pipfile` pins), a venv built with `uv` from `Pipfile.lock`, checking the lock's hashes as `pipenv sync` does. That venv lives outside every checkout, under `~/.cache/minmatar-venvs/` (`CI_LOCAL_VENVS` moves it), is named after the lock file's hash so every worktree with the same lock shares one, and is linked as `backend/.venv` (or `bot/.venv`) so `pipenv run` uses it too. A checkout that already has an environment, as CI does, never builds one. When neither works the check prints the reason in one line. The test database's `backend/.test-db/` folder is created on first use. Hooks run without your login shell, so when the `node` on PATH is older than CI's Node 22, the checks use one from nvm (`~/.nvm/versions/node/`) instead. A fresh cloud container also needs the MySQL headers, since `mysqlclient` builds from source: `apt-get install -y default-libmysqlclient-dev pkg-config build-essential`, and `pip install uv` if it has no uv.

Backend tests never run on the cached database itself. `backend/ci_test_db.py migrate` keeps `backend/.test-db/template.sqlite3` migrated and nothing else, and each run empties `.test-db/run/` (the parallel workers' clones included) and copies it there first, so rows a run leaves behind (a `TransactionTestCase` flush, a crashed worker, the migration tests) can't fail the next one. A warm run takes seconds to under a minute (the whole suite is about 40 seconds); the first run in a new worktree builds the template and takes about three.

## How CI is split

GitHub CI runs every test on every pull request that can be affected; it is split so the slowest job is short, not so fewer tests run. Each speedup has a repository variable that turns it off (Settings → Secrets and variables → Actions → Variables); unset means on.

| What | How | Off switch |
| --- | --- | --- |
| Skip suites a pull request can't affect | `scripts/ci_changes.py` maps the changed files to the bot and voice suites: they run only when `bot/`, `voice/` or `backend/voice/` changed. The backend suite runs on every pull request: its tests read website pages and data, docs, rules and scripts, and `test_docs` fails when a doc names a path a change renamed. A change to a workflow, to the map, or to a file outside the known areas runs everything; so does every push to `main`. | `CI_SKIP_BY_PATH=false` |
| Backend shards | `testrunner.py --shard I/N`: every shard discovers the whole suite and keeps its own test modules, balanced by `backend/ci_test_timings.json`. `backend-coverage` checks every discovered test ran in exactly one shard (`ci_parity.py shards`), combines coverage and checks the changed lines. | `CI_BACKEND_SHARDS=[1]` |
| Faster coverage | `COVERAGE_CORE=sysmon` (Python 3.12's `sys.monitoring`): the same executed lines as the C tracer, about 40% less time on this suite. | `CI_COVERAGE_CORE=ctrace` |
| e2e shards | `run.mjs --shard I/N`: each shard takes a run of neighbouring specs, balanced by `testing/e2e/timings.json`, and smoke pages fill the lighter ones (`docs/testing/e2e.md`). `e2e-shards` checks every test ran in exactly one (`ci_parity.py e2e-shards`). | `CI_E2E_SHARDS=[1]` |
| e2e smoke pages in parallel | `run.mjs --concurrency`: only tests marked `read_only` overlap (`docs/testing/e2e.md`). | `CI_E2E_CONCURRENCY=1` |
| Test plan | Both sides at once; an edit that keeps the plan reuses its pass (`docs/testing/verification.md`). | `CI_TEST_PLAN_REUSE=false` |

A new push to a pull request cancels the runs for its old commit. Failing backend tests show as annotations on the run, each with the command that runs it locally.

`scripts/ci_parity.py` compares two runs of one commit: the tests that ran and their results (`tests`, across shards), the executed lines (`coverage`, coverage.py or istanbul JSON) and e2e results (`e2e`, across shards). Run it on a reference run (every switch off) and a normal run when changing how CI is split.

Refresh the shard timings now and then (a module without a time is weighed by its test count, so a stale file only unbalances the shards):

```bash
cd backend && CI_TEST_TIMINGS_OUT=ci_test_timings.json pipenv run python manage.py test --settings=app.settings_test --parallel 4 --exclude-tag migration
```

Outside CI the test settings cap `--parallel auto` at 4 processes (`DJANGO_TEST_PROCESSES` overrides it), and with `--keepdb` the workers' database clones are made again from the migrated database on each run, so a clone with an older schema is never reused.

## The hooks

`scripts/agent_hooks.py` holds both hooks, for both clients. They are registered in `.claude/settings.json`, and `scripts/sync_agent_config.py` generates `.cursor/hooks.json` from it (edit the Claude file, then run the sync).

- **Before a shell command** (Claude `PreToolUse` on Bash, Cursor `beforeShellExecution`). Claude starts the hook only for the commands it checks: each handler has an `if` filter (`Bash(gh pr *)`, `Bash(gh issue create*)`) and passes its kind (`pr`, `issue`), so a compound `gh pr create && gh issue create` is checked once per part. Cursor has no `if`, so `sync_agent_config.py` turns these into one unfiltered hook that checks every kind:
  - `git push` is not checked. CI on the pull request runs the checks and the test plan (`.github/workflows/verification.yml`).
  - `gh pr create` and `gh pr ready` run `scripts/check_pull_request.py` on the description. Drafts skip it, as CI does. Among its checks: a change to the pilot MCP (a file in `backend/agent_access/` other than tests, migrations and management commands, or its tool contract) needs the `/mcp/` page changed too, or a reason naming `/mcp/` under "Docs updated, or why none needed:".
  - `gh pr edit --body ...` checks the description, and not on a draft.
  - `gh issue create` runs `scripts/check_issue.py` on its `--label`s and body: at least one type label from `.github/labels.json`, and for a significant feature a design link or a person's sign-off (`.claude/rules/issues.md`). `--web` isn't checked; the browser form sets the labels.
  - A failure blocks the command and tells the agent what failed.
  - The hook reads the description from `--body-file`, from a heredoc (`--body "$(cat <<'EOF' ...)"`) or from a quoted `--body`. When it can't read it, it asks for `--body-file`.
- **Issue claims** (`scripts/issue_claims.py`, so two people or their agents don't build the same thing):
  - **When a prompt names an issue** (Claude `UserPromptSubmit`, Cursor `beforeSubmitPrompt`), as `#123`, `issue 123` or an issues URL, the hook looks it up with `gh`. When someone else looks to be on it (assigned, an open pull request of theirs references it, or a comment of theirs in the last 30 days says so), the person is shown who. Claude is also told to ask before changing code for it, and to claim an unclaimed issue before working on it: `gh issue edit N --add-assignee @me` with triage access or more, else a comment. Cursor's prompt hook can only show the warning.
  - **Before `gh pr create`**, every open issue the description closes or refers to must be claimed by the person opening it (assigned, or a comment of theirs); the hook blocks with the command to run. When someone else looks to be on one, the person is asked to confirm (`ask`) instead of the command running straight away.
  - The issues are looked up on the `upstream` remote's repository when there is one (a fork), otherwise `origin`'s. Both `github.com` URLs and SSH host aliases (`git@github-work:owner/repo.git`) are understood.
  - When `gh` is missing, signed out or offline, the claim checks say nothing and block nothing.
- **After a file edit** (Claude `PostToolUse` on Edit/Write, Cursor `postToolUse` on Write): a backend `.py` file is formatted with black, silently, and a backend or bot `.py` file is checked with flake8 (`bot/` isn't black-formatted). Only flake8 errors go back to the agent. The hook doesn't tell it to re-read a reformatted file: Claude Code notices the change and asks for a re-read only when the next edit needs one.
- **After a website file edit** (a `.astro`, `.ts`, `.js`, `.mjs`, `.scss` or `.css` file under `frontend/app/src/`): `frontend/app/testing/conventions/check_files.ts` checks that file against the convention rules of `testing/conventions/rules.ts` (design tokens, Rust components, layout, accessibility and usability copy) and their `baseline.json`, the same ratchet `npm run test` runs. A rule the file breaks goes back to the agent with its reason and lines, so it is fixed while the file is open instead of at push time. It takes well under a second, says nothing when the file passes, and skips rules that need the whole tree (`unused_i18n_key`). Without `node_modules` it is skipped.

- **When a session starts** (Claude `SessionStart`, Cursor `sessionStart`): one environment check, so a test run doesn't crash on setup first. When the `node` on PATH is older than CI's Node 22 and nvm has one, it is put first on PATH for the whole session (Claude: `CLAUDE_ENV_FILE`; Cursor: the hook's `env`). Native modules in `frontend/app/node_modules` built for another Node, and a missing backend virtualenv, are reported with the command that fixes them. Nothing is said when all is well.

Hook output goes into the agent's context, so it is kept short: nothing on success, and only the failing lines otherwise.

Cursor documents hooks for cloud agents too, from the repo's `.cursor/hooks.json`. Its `afterFileEdit` event can't send anything back to the agent, so the edit hook uses `postToolUse`.

### Where the hooks don't run

A cloud thread in a Claude project runs none of the hooks in `.claude/settings.json`, and neither does a cloud session with several repositories ([Claude Code docs](https://code.claude.com/docs/en/settings#settings-in-cloud-sessions)). Cloud threads also can't use `gh pr`, only `gh api`. There, open and edit pull requests with `scripts/open_pull_request.py`. It lints the files the branch changed (black, flake8, the frontend conventions) and runs `scripts/check_pull_request.py` on the description. When the branch changes the website it then runs `frontend-tests`, `frontend-types` and `rust-browser` from `ci_local.py`, which takes 5 to 9 minutes in a cloud container (each pass is remembered for the same files, so a run that was cut off carries on; `--no-tests` skips them, and drafts and `--edit` don't run them). It sends nothing to GitHub until everything passes:

```bash
python3 scripts/open_pull_request.py --title "Fix it" --body-file body.md
python3 scripts/open_pull_request.py --edit 123 --body-file body.md
```

`--check-only` runs the checks and stops. It doesn't look up issue claims, so check those by hand (`.claude/rules/issues.md`).

## Not hooks

The `backend-review`, `frontend-review`, `usability-review` and `architecture-review` skills need judgment, so they stay skills. The hook only checks that their results are in the description; for the architecture review, `scripts/check_pull_request.py` decides whether one is needed from the paths, new files and added lines of the diff. The Rust component library and new-pattern justifications have to come from a person (`.claude/rules/pull-requests.md`), so the hook blocks without them rather than letting an agent write them.

`backend/app/tests/test_agent_hooks.py` tests the command parsing, the client replies and the check selection; `backend/app/tests/test_open_pull_request.py` tests `scripts/open_pull_request.py`.
