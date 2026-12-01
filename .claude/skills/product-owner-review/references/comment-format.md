# Change request format

One review per pull request, written to the contributor: direct, specific, no praise padding, no lecture. Every
ask names a file and line and says what to do. Group by severity; leave out empty groups.

```markdown
Product-owner review of <short sha>. <One sentence: what this pull request does, in pilot terms.>

**Must fix before merge**

1. **<short title>** (`<file>:<line>`): <the problem and its concrete failure>. <What to change.> (<rule>, if any)
2. **Merge conflicts with `main`**: rebase onto `main` and regenerate migrations / `openapi.json` / `api.d.ts` if they collide.
3. **CI `<check>` is red**: <the first failing line from the log, if short>.

**Should fix**

- <file>:<line>: <problem>. <ask>.

**Nits** (optional, don't block)

- <file>:<line>: <one line>.

**Fits the system?** <One or two sentences only when there is an architecture point: "This adds a second
Discord-post helper; use `backend/discord/helpers.py` like the rest of the app.">

Push the fixes to this branch and re-request review; the next product-owner pass reviews the new head.

<!-- product-owner-review sha=<full head sha> verdict=changes-requested -->
```

Rules:

- Blockers and majors go under "Must fix"; minors under "Should fix" or "Nits". Don't inflate a nit into a
  blocker to get it done.
- Quote at most one short line of code per finding. Link nothing private (canvases, Sentry, Discord) unless the
  pull request already links it.
- Never paste exploit detail for a security finding into a public pull request: say "access check missing on
  `<file>:<line>`, see the owner" and tell the owner the detail in the report.
- On your own pull requests the same body goes out as a comment (`--comment`), because GitHub refuses a change
  request on your own pull request.
