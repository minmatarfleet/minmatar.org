# End-to-end tests

`frontend/app/testing/e2e/` loads real pages in Chromium: the Astro dev server against the Django backend on a seeded SQLite database. Unit tests check functions; these check that a page renders for each kind of pilot, without errors, and that a feature works from the browser.

```bash
cd frontend/app
node testing/e2e/run.mjs                    # every test
node testing/e2e/run.mjs --list             # the test names
node testing/e2e/run.mjs --grep 'GET /fleets/ as member'
node testing/e2e/run.mjs --file testing/e2e/specs/fleets.e2e.mjs --shots ../../e2e-shots
node testing/e2e/run.mjs --related testing/e2e/specs/fleets.e2e.mjs   # the spec and those it could clash with
node testing/e2e/run.mjs --concurrency 4    # smoke pages 4 at a time
node testing/e2e/run.mjs --shard 1/5        # the first of five parts, as CI runs them
node testing/e2e/run.mjs --keep-site        # keep astro dev running for the next run
node testing/e2e/run.mjs --stop-site        # stop it
```

- `--related` runs the specs you name, the specs that visit one of the same pages or use one of the same personas, and the smoke loads of those pages. A spec that passes alone can fail beside another that changes the same persona's data; this runs both before CI does.
- `--concurrency N` (or `E2E_CONCURRENCY`) loads consecutive tests marked `read_only` (the smoke matrix) N at a time. Every other test still runs alone, in its place (`pool.mjs`), so a spec that writes never overlaps another test. Results print in the same order either way.
- `--shard I/N` runs one of N disjoint parts (`shard_tests` in `pool.mjs`), always the same tests for the same specs. The specs are cut, in their usual order, into N runs of neighbours that take about as long (`timings.json`: seconds per spec in CI); smoke pages fill the lighter shards. Each shard has its own database, and adding a spec can move the cuts, so a spec must pass without the specs before it: seed what it needs, don't count on what another left behind.
- `--timings e2e-*/results.json` writes `timings.json` from the results in the artifacts of one CI run. Refresh it now and then; a spec without a time is weighed by its test count, so a stale file only unbalances the shards.
- `--keep-site` leaves the website running after the run and reuses it on the next run from the same checkout and port, which saves its start and first compile. The backend and its seeded database are new on every run.
- Before starting, the runner loads each native module (better-sqlite3) in this Node and runs `npm rebuild` once for one built for another Node version (`preflight.mjs`).

It needs Node 22 (`.nvmrc`), the backend virtualenv (`E2E_PYTHON`, else `backend/.venv`, which `scripts/ci_local.py` builds with `uv` when pipenv can't, else pipenv's), `node_modules`, and Chromium (`npx playwright install chromium`; without it, the one in `$PLAYWRIGHT_BROWSERS_PATH/chromium`, as in a cloud container). Where cdn.jsdelivr.net is refused, the site's libraries come from the same npm packages, kept in `~/.cache/minmatar-cdn/` (`testing/helpers/browser.mjs`), so a cloud thread needs no setup of its own. `python3 scripts/ci_local.py --e2e` runs it with the other checks.

`--grep` takes a whole test name or title, not part of one; when nothing matches, the runner lists the closest names. A failing test prints each problem once: lines that differ only in their numbers (repeated WebSocket errors, say) are folded into one with a count.

## The stack

`stack.mjs` starts:

- **The backend** with `app.settings_e2e` (the test settings: no network, inline Celery, no Discord or ESI) on a copy of the migrated test database template (`backend/.test-db/template.sqlite3`, which `scripts/ci_local.py` keeps; created on first use), seeded by `manage.py seed_e2e`.
- **The website** (`astro dev`) pointed at it, with `.env.BUILDONLY` and real date formats.

Both listen on `127.0.0.1` (ports 8090 and 4390; `--backend-port`, `--frontend-port`). Logs are in the `--work` directory.

`seed_e2e` (`backend/app/management/commands/seed_e2e.py`) builds on `backend/tech/testdata.py` and prints a token per persona:

| Persona | Who |
| --- | --- |
| `anonymous` | not signed in |
| `outsider` | signed in, no character |
| `member` | an alliance pilot with a main character and no extra rights |
| `admin` | superuser, CEO of the member corporation, FC of the seeded fleets |
| `coordinator` | a pilot from another alliance, invited as a coordinator of the `e2e-push` campaign |
| `fc` | an alliance pilot in Pulse / Fleet Commanders, not a superuser |
| `applicant` | Teo Harrowind, an invented pilot on trial whose application to Capitals / Dreads waits for review |
| `joiner` | Ash Corvalis, an invented pilot with 5M skill points in no corporation of ours, who can apply to one |
| `leader` | Lena Corvus, an invented pilot who is a director of the member corporation and a chief of Capitals / Carriers, with no other right |
| `recruiter` | Halla Brenn, an invented alliance pilot who accepts applications and leads no corporation |
| `two_corps` | Sela Draith, an invented pilot who is a director of Cinder Vanguard, and of the member corporation with an alt, with no other right |
| `alt_ceo` | Corin Vale, an invented pilot who accepts applications and whose alt is the CEO of Two Rifters, an associate corporation |
| `dual_citizen` | Rhea Solvan, an invented pilot in the member corporation, flagged as a dual citizen, whose alt Ivo Marr flies in another alliance |

Which persona can see a gated page: the runner writes each persona's `/api/users/me/gates` answer (superuser flag, permissions, features) to `personas.json` in the `--work` directory, and a page that answers 403 points there. Find the gate the page checks (`can(gates, '…')`) and pick a persona that has it, before writing the test.

The data: the alliance and a member corporation, a corporation on trial that asks applicants for 20M skill points (Cinder Vanguard, `_corporation_applying.py`), a quiz link four people finished the quiz through (`_quiz_links.py`), eight accepted pilots with one of each status for the Recruits tab (`_recruits.py`), the Homebase staging, a doctrine fitting, a Fortizar (structure) fitting, a pending change request on each of the two, a live fleet (123, "Whelp fleet", which runs the AC Rifter so a pilot can pick a ship) and a finished one (124), a live disclosed campaign (`e2e-push`, "E2E Push") with Battles on, a produced industry product (the Rifter, 587) so the order form renders, and a standard freight route (Jita Depot → Amamake Freeport) so the freight calculator can price a haul, LP store offers for three militias (deep, thin, needing tags, without a price) so the LP store page can plan a conversion, a refinery with no taxes set (Amamake - E2E Refinery) so pilots can suggest them, an industry order (3531) for ten Rifters, which opens the planner without the SDE snapshot, a market at Amamake Freeport with eleven items to restock, one well stocked and fits with none on contract, and another pilot's seeding order on its way (`seed_market_restock`, for Market seeding), what sold in Amamake in November 2026 (`_market_report.py`, for the economic report's list of items), a tracked alliance ("E2E Hostiles") with four capital pilots, and the eight character roles, with the admin's alt filled in from skills. Capitals / Dreads (group 950) holds the chief's membership review (`_membership_review.py`): three invented applicants, two members and a former member, with hulls, skills, trials, fleets and decision history; the admin is its chief. It also has three invites (`_tribe_invites.py`): one that arrived, one whose DM was refused and one declined. Three finished fleets (3788, 3789, 3790; `_srp_losses.py`) hold the member's ship losses: one to submit, three to pick from, and one for each answer SRP gives, plus two other pilots' claims waiting on 3788. The Fleet Schedule (`_fleet_schedule.py`) has a training fleet and two tribe fleets open to the alliance, one of them of the FC's own group. Buyback (`_buyback.py`) has stock in Amo, two purchases of the member waiting, and enough finished sales for a second page of History. A second industry order (3817, `_industry_order.py`) has Typhoons and a navy battleship, a claim, two coordinators and an LP offer, for the order's tabs. The Supply Chain (`_supply_chain.py`) has 23 ships, a component and a mineral, with market sales, contracts, finished jobs and buyback. Add what a new test needs to `seed_e2e`, not to the test.

## What every page load checks

`harness.mjs` `visit(persona, path, { width, expect_status, token_fix, cover_drift })` opens the page and records (it snoozes the "Your tokens need updating" dialog, which would otherwise cover every page for the seeded pilots, unless `token_fix: true`, holds the picture behind the page still unless `cover_drift: true`, as drawing it without a GPU slows every desktop test, and starts with the seeded deployment's banner hidden, as it covers buttons at the foot of the page):

- the HTTP status (any 4xx/5xx unless it is the expected one);
- a page cut off mid-render (no `</html>`: a component threw after the page started streaming);
- console errors and uncaught exceptions;
- htmx errors (`htmx:responseError`, `sendError`, `swapError`, `targetError`);
- a partial fetched twice in one load;
- any 5xx from the site;
- partials that load with the page and never finish (it waits for every `hx-trigger="load"` slot first).

A test fails on any of these unless it calls `allow('<text>')` for a known one. Off-site scripts, styles and fonts (the CDN libraries) load and are cached for the run; other off-site requests (images, ESI, analytics) are refused, so pages render the same in CI.

## The smoke matrix

`routes.json` lists pages and the status each persona gets:

```json
{ "path": "/fleets/upcoming/", "expect": { "anonymous": 200, "outsider": 403, "member": 200, "admin": 200 } }
```

`frontend/app/testing/e2e/specs/smoke.e2e.mjs` makes a test per persona (`GET /fleets/upcoming/ as member`) and one at 390px (`... as member @390px`; `"phone": "<persona>"` picks another persona). A new page goes in this list. A page that reads the SDE snapshot gets `"needs_sde": true`.

## Feature specs

A spec is a file in `frontend/app/testing/e2e/specs/` ending in `.e2e.mjs`:

```js
import { assert, test } from '../harness.mjs'

test('member opens the live fleet', async ({ visit }) => {
    const { page } = await visit('member', '/fleets/upcoming/123', { expect_status: 200 })
    assert.match(await page.locator('main').innerText(), /Whelp fleet/)
}, { needs_sde: true })
```

`page` is a Playwright page: click, fill, wait for an htmx swap, then assert. Its name in a test plan is `frontend/app/testing/e2e/specs/<file> > <title>` (`docs/testing/verification.md`).

## The SDE snapshot

Pages that read ship, system or item data need the SDE snapshot (`docs/frontend-sde.md`). The stack uses `SDE_PATH`, this checkout's snapshot, or the main checkout's (worktrees don't have the 550 MB file). Without one, tests marked `needs_sde` are reported as skipped; CI has no snapshot.

## CI

`.github/workflows/e2e.yml` runs every test on pull requests that change `frontend/app/` or `backend/`, and nightly on `main` (a failure opens an issue). It runs in five jobs side by side (`--shard`; the `CI_E2E_SHARDS` repository variable, `[1]` for one job), each with its own servers and seeded database, and the `e2e-shards` job checks that every test ran in exactly one. Each loads smoke pages 4 at a time (the `CI_E2E_CONCURRENCY` repository variable; `1` runs everything one at a time) and starts astro dev without a file watcher (`E2E_NO_WATCH`). Screenshots of every page at both widths, the results and the server logs are in the run's `e2e-1` to `e2e-5` artifacts.
