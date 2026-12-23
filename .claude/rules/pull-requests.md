# Pull requests

Every pull request description follows `.github/pull_request_template.md`, including ones opened with
`gh pr create --body` (the template is only pre-filled in the browser). `.github/workflows/pull-request.yml` runs
`scripts/check_pull_request.py` on it and fails when a control that applies is missing.

- **Issue**: under "Issue:" write `Closes #123` when merging the pull request finishes the issue (GitHub closes it),
  or `Refs #123` when it is part of one or related and the issue stays open; one per line. With no issue, tick "No
  issue for this change" and say why on that line (a Sentry fix, a help ticket link). Look for the issue first
  (`gh issue list --search`), and don't write `Closes` for an issue the pull request only partly does.
- **Website changes** (`frontend/app/`): run the `frontend-review` skill (`.claude/skills/frontend-review/SKILL.md`)
  on the final diff, fix what it finds, and paste its result under "Frontend review".
- **Screens pilots see** (`frontend/app/src/`): also run the `usability-review` skill
  (`.claude/skills/usability-review/SKILL.md`) on the same diff, at 390px and desktop, and paste its result under
  "Usability review".
- **Backend changes** (`backend/`, `bot/`): run the `backend-review` skill (`.claude/skills/backend-review/SKILL.md`)
  the same way, under "Backend review".
- **Architecture** (a Celery task or schedule, a migration, a backend app, an ESI, Discord, zKillboard or other
  external call, a cache write, the desktop contract): run the `architecture-review` skill
  (`.claude/skills/architecture-review/SKILL.md`) on the final diff, ideally in a subagent given only the diff, and
  paste its result under "Architecture review". Run it on the plan too, before building. A **new pattern** (one
  `docs/architecture/patterns.md` doesn't list) needs a person's justification, exactly as below for Rust: **never
  write it yourself**; ask why the existing patterns couldn't be used, record their words and GitHub handle, and add
  the pattern's row to `patterns.md` in the same pull request.
- **Shared Rust components and tokens**: adding to `frontend/app/rust/library.ts`, changing a component listed
  there or a composition, or changing a token in `frontend/app/src/styles/properties/` needs a person's
  justification in the "Rust component library" section. **Never write it yourself.** Ask the person why the
  existing library could not be used as is (or why the shared component must change), and record their words and
  GitHub handle. Without one, the pull request isn't ready: say so instead of filling the section.
  A **bug fix** needs no justification: the component or token does what it already claimed to, with no new
  component, prop, variant, token or look. Tick "This pull request only fixes a bug in a shared component or token"
  and link the issue or say what was broken under "Bug:". If the fix changes how the component looks or behaves for
  callers that weren't broken, it is a change, not a bug fix.
- **The person's GitHub handle**, wherever a justification or sign-off records it, is the account the session acts as:
  `gh api user --jq .login`. Look it up; don't ask for it.
- **Test plan**: list each behaviour and edge case the change has, with the test that shows it, before writing the
  code (the `verify-feature` skill). CI runs every named test on the branch and on the base branch, where at least
  one of the new tests must fail (`docs/testing/verification.md`). "No behaviour changed" needs a reason.
- **Documentation**: when the change alters anything a doc describes (`docs/`, READMEs, `.claude/rules`, skills),
  update that doc in the same pull request. The check lists docs that name the files you changed.
- **The MCP and its page**: a change to the pilot MCP (`backend/agent_access/`, its tools, who gets them, how apps
  sign in) updates the public `/mcp/` page that explains it in the same pull request: the tool list in
  `frontend/app/src/data/mcp/tools.ts`, `src/pages/mcp/` and the `mcp.*` strings. The check fails a pull request
  that changes a file in `backend/agent_access/` (tests, migrations and management commands aside) or the tool
  contract without a change under `src/data/mcp/` or `src/pages/mcp/`. A copy-only fix in `ui.ts`, or a change the
  page doesn't show, passes with a reason under "Docs updated, or why none needed:" that names `/mcp/`.
- Re-run the reviews after the last change, not before it: the results describe the final diff.

A hook (`scripts/agent_hooks.py`, see `docs/agent-ci-hooks.md`) checks the description on `gh pr create`, `gh pr ready`
and `gh pr edit --body` (a second or two). When it blocks a command, fix what it reports. Pass the description with
`--body-file` so the hook can read it. `git push` isn't gated and the test plan isn't run locally: GitHub CI runs both
(`.github/workflows/verification.yml`). Run the tests for what you changed before pushing, then watch the pull request
and fix what CI reports until it is green.

**In a cloud thread the hooks don't run and `gh pr` is refused.** Open and edit pull requests with
`scripts/open_pull_request.py`, never with a bare `gh api`: it lints the changed files, checks the description, runs
the website checks when the branch changes `frontend/app/` (unit tests, types, the affected stories in Chromium), and
sends nothing until all pass. Give the command its longest timeout (10 minutes); if it is cut off, run it again and it
carries on. Don't run those checks separately first.

```bash
python3 scripts/open_pull_request.py --title "Fix it" --body-file body.md
python3 scripts/open_pull_request.py --edit 123 --body-file body.md
```

Check the description locally before opening the pull request:

```bash
python3 scripts/check_pull_request.py --body-file body.md
python3 scripts/verify_test_plan.py --body-file body.md
```
