# Campaign battles: fixes and Battles tab redesign: build plan

**Status:** planned, not started. One pull request carries all of it.

**Goal:** Make every row on a campaign's Battles tab agree with what happened, and rebuild the tab to the
redesign: one battle reads as one unit, the ISK shown is the ISK our side destroyed, and three-way, pre-start and
hand-added battles say what they are.

**Sources:**

- Fact check: [Campaign Battles - Research](https://claude.ai/artifact/2z9pEcLyJVfrVNTp47GZHf). 198 rows of the
  Second Providence War were checked against br.evetools, each finding with a verdict.
- Design: [Campaign Battles - Redesign](https://claude.ai/artifact/UkRaLqjW4UyVTTSGWz66Cj). Default, Compact and
  Advanced views, a phone board, and the "How we count battles" dialog. It replaces the older
  [Campaign Battle Reports](https://claude.ai/artifact/UbTiCKDeHc3CKsrzgx2T5b) design.

**Decisions made:**

| Topic | Decision |
| --- | --- |
| Main battle link | The redesign's "Battle →" (our own page) waits for [#3570](https://github.com/minmatarfleet/minmatar.org/issues/3570) (`/brs/<identifier>`). Until then, the rows link to br.evetools, labelled **BR ≈** as approximate. |
| Scope of the pull request | Everything below ships in one pull request: backend fixes, new API fields, and all three views plus the phone layout. |
| Undisclosed phase | As designed: a battle that started before the campaign's `start_at` gets the **Undisclosed phase** tag and still counts. No new "counting from" date. |
| Out-of-Providence fights (Catch, Kamela) | In scope: they are CVA holdings. No code change; the dialog lists the areas. |
| War totals | Unchanged. A kill counts only when an ally is on its attacker list (`SideOutcome.DESTROYED`). Most findings are about how battles are shown, not what is counted. |

## Findings this plan closes

| Finding (research) | Verdict | Closed by |
| --- | --- | --- |
| Counted with no allied pilot (YWS0-Z Dec 9) | Bug in `_engagements` | Task 1 |
| Report battles show 0 v 0 and are exempt from the side rule | Sides are never computed for report mails | Task 2 |
| Raw system ids (7MD-S1, HP-64T) | Systems not loaded in eveuniverse | Task 3 |
| Oct 31 B-WPLZ report: 23.7B on the site, 44.5B on the BR | Import incomplete | Task 4 (operations) |
| Our pilots on the enemy's BR team; Groups list an alliance not on the BR | Display: three-way fights, all-sides ISK | Tasks 5, 6, 10 |
| Pre-campaign fights count without saying so | By design, but unlabelled | Tasks 5, 10 |
| Third-party row with our pilots in its BR | Site is right, the BR window overlaps | Tasks 5, 10 |
| ISK and row time differ from the linked BR | Link opens the system's busiest hour | Task 7 |
| 5-per-side rule "not applied" | Applied per battle; system rows looked like battles | Task 10 (grouping) |
| NPSI tag missing | Probably right; can't be checked from the page | Tasks 5, 10 |
| Scope outside Providence | Not a problem | Task 11 (dialog copy) |
| List not strictly time-ordered | Systems in the order fighting reached them | Task 10 (grouping) |

## Backend

All in `backend/campaigns/`. Every task names the test that shows it: it passes on the branch and fails on
`main` (`docs/testing/verification.md`).

### Task 1: Third-party fights no longer join our battle

`rebuild_feed_battles` chains mails in one constellation with no gap over `BATTLE_GAP` (30 min). Then
`_engagements` (`backend/campaigns/services/battles.py`) keeps every mail in any system where an ally appeared anywhere in the
chain. So a third party's fight hours later in "our" system becomes part of our battle, with the br.evetools link
on its hour.

- [ ] In `_engagements`, a mail stays on our battle only when an ally-involved mail (`outcome != OTHER`) **in the
      same system** is within `BATTLE_GAP` of it. All other mails in the group go to the rest pile, which is a
      third-party battle when `is_battle(*split_sides(rest)[:2])`, as today.
- [ ] The rest pile can now hold mails from systems we fought in. Split it into runs on the same gap rule, so
      two unrelated third-party fights don't merge either.
- [ ] Tests (`backend/campaigns/tests/test_battles.py`):
  - An ally kill at 17:55 and a third-party brawl (5 v 5) at 20:00 in the same system, in one chain, give two
    battles. The 20:00 one is `third_party=True`, and our battle's ISK, systems and pilots leave it out.
  - An ally kill and a third-party kill 10 minutes apart in the same system stay in one battle (unchanged).
  - Ally fights in two systems of one constellation, 20 minutes apart, stay one battle (unchanged).

### Task 2: Sides for battle reports

Report mails are recorded through `record_feed_killmail`, but the battle shows `our_pilot_count = 0` and
`their_pilot_count = 0`. On the four live reports, `participants_recorded` is false and the sides never fill in.

- [ ] Make `import_report` record participants (`participants(raw, sides)`) for each mail from the feed's
      `raw_killmail`, as `backfill_participants` does, before `refresh_battle`.
- [ ] `classify()` keeps reports as `kind=battle` whatever their size, but sets the real side counts.
- [ ] A new `sides_known` (derived: every mail has `participants_recorded`) drives the "Sides unknown" tag.
- [ ] Tests: a report import with raw mails gives non-zero `our_pilot_count` and `their_pilot_count`, and is still
      `kind=battle` at 3 v 1. A report whose mails have no raw mail reads `sides_known=False`.

### Task 3: Load system names

`battle_views._row` falls back to the raw id when `EveSolarSystem` lacks a system.

- [ ] Data migration: load the solar systems of the campaign regions that are missing, Catch included, from the
      SDE data already used for eveuniverse seeding. No network in a migration.
- [ ] In `refresh_battle`'s Celery path (not a request), queue a load of any system on the battle that
      `EveSolarSystem` lacks, through `EsiClient` and the `esi_budget` gate. Tests mock the client
      (`app/test_network_guard.py` blocks the network).
- [ ] Tests: a battle in 30001232 lists `7MD-S1` after the migration; an unknown system queues exactly one ESI
      load, and none when the system exists.

### Task 4: Rebuild production (operations, after deploy)

- [ ] `rebuild_campaign_battles` for `second-providence-war` (all hours), so Task 1 splits the existing battles.
- [ ] Re-import the Oct 31 B-WPLZ report and compare its mail count and ISK with the br.evetools report (about
      44.5B). If it still falls short, record why in the pull request (zKill window, `drop_systems_without_allies`).
- [ ] Spot-check the research's flagged rows: 61 (now third party), 11, 27, 49, 129, 130, 134 and 190 (Mixed
      sides), and 2 and 110 (names).

Give the commands with the `production-command` skill. They are not part of CI.

### Task 5: New battle fields

Store these on `CampaignBattle`, set in `refresh_battle` / `classify()` (the cached-aggregates pattern in
`docs/architecture/cached-aggregates.md`), so the list endpoint stays at a fixed number of queries.

| Field | Meaning |
| --- | --- |
| `isk_ours` | ISK of mails with `outcome=DESTROYED`: ships our side killed. `isk_destroyed` stays as everything that died. |
| `mixed_sides` | The battle's mails hold a pilot from a campaign third-party party, or ally pilots land in both camps of `split_sides`. |
| `allied_count` | Pilots on our side from the campaign's ally parties: the "X of Y allied" in the NPSI tooltip. |
| `near_battle` | On a third-party battle: our battle that overlaps it in time (within `BATTLE_GAP`) and shares a system. Null otherwise. |

Derived in the view, not stored:

- `undisclosed_phase`: `started_at < campaign.start_at`.
- `sides_known`: from Task 2.

Per system (`battle_views.battle_systems`):

- [ ] Add `isk_ours` and `ended_at` next to `isk_destroyed` and `started_at`. `_SystemStats` already reads
      every mail.

Migration: add the four columns, then backfill them with `refresh_battle` for every battle of counting
campaigns, run in batches.

Tests:

- [ ] `isk_ours` leaves out a third party's kill and our losses.
- [ ] `mixed_sides` is set for a three-camp battle and for allies split across camps, and unset for a clean
      two-sided fight.
- [ ] `near_battle` is set when a third-party fight overlaps ours and unset 2 hours later.
- [ ] `undisclosed_phase` is set for a report on Nov 7 when the campaign starts Nov 29.

### Task 6: API: list, filters, sort and stats

`GET /api/campaigns/{slug}/battles` (`backend/campaigns/endpoints/get_battles.py`) gains query parameters; the defaults keep today's
behaviour:

- `sort`: `newest` (default), `isk` (by `isk_ours`) or `pilots`.
- `size`: `all`, `small`, `medium`, `large` or `huge`. Pilot-count tiers, taken from the design's tier labels
  and defined once in `constants.py`.
- `with_alliance`: an ally alliance id.
- `system`: a solar system id.
- `day`: an EVE date (`YYYY-MM-DD`) for the day strip.
- `show`: `ours`, `third_party` or `all`. This replaces `third_party=true`; keep the old parameter working as an
  alias.

`CampaignBattleOut` gains `isk_ours`, `mixed_sides`, `allied_count`, `near_battle` (id, start and our alliances),
`undisclosed_phase`, `sides_known`, a `size` tier, and per-system `isk_ours` and `ended_at`.

New endpoint, `GET /api/campaigns/{slug}/battles/stats` (its own file, `get_battle_stats.py` in `backend/campaigns/endpoints/`),
with the same access check and filters:

- Header numbers: battles, ISK we destroyed, ISK of all sides, and the largest battle.
- Facet counts for each filter value (show, size, with, system).
- ISK per EVE day, split into ours and third parties, for the day strip.
- The largest battles (up to 4) for the Default view's headline cards.

Then:

- [ ] Regenerate `openapi.json` and `api.d.ts` (`.claude/rules/api-types.md`), and alias the new types in
      `src/types/api.minmatar.org.ts`.
- [ ] Tests (`backend/campaigns/tests/test_api.py`, `backend/campaigns/tests/test_public_view.py`):
  - Each filter and sort.
  - `third_party=true` still works.
  - The stats endpoint matches the list, and its facet counts add up.
  - An undisclosed campaign's stats are refused to the public, like the list.
  - Query count stays fixed as battles grow (`assertNumQueries`).

### Task 7: br.evetools links at the start hour

`brtools_links` opens each system on its **busiest** hour, so the BR can show another fight, and its first kill
doesn't match the row time.

- [ ] Link the hour the fighting in that system started (`_SystemStats.started_at`), and add a second link when
      that system's fighting reaches into a later hour (`links: [{hour, url}]` per system).
- [ ] The battle's own BR ≈ link is its first system's start-hour link.
- [ ] Tests: a system fought 18:17–20:40 gives links for 18:00, 19:00 and 20:00, starting at 18:00. A
      single-hour system gives one link.

## Frontend

All in `frontend/app/src/`, built with Rust components (`rust-components` skill). Find the existing component
before writing markup. Strings go in `i18n/ui.ts`.

### Task 8: Data helpers

- [ ] `helpers/campaign_battles.ts`:
  - Group rows by EVE day.
  - A battle's header line: systems, X v Y, ISK ours, tags.
  - Tag list and order: Not us, Undisclosed phase, Mixed sides, "next to our fight", NPSI, Sides unknown.
  - Size tier labels.
  - The text for the near-battle line.
- [ ] `helpers/api.minmatar.org/campaigns.ts`: pass filters through, and add `get_campaign_battle_stats`.
- [ ] Unit tests (Vitest) for each helper, including a battle with every tag at once and a report with
      unknown sides.

### Task 9: Default view

Replace the table in `CampaignBattlesTable.astro` / `CampaignBattleRows.astro`, served by
`pages/partials/campaign_battles_component.astro`:

- [ ] **Top of the tab:** the View switch (Default, Compact, Advanced) and the Battles / Kills switch.
- [ ] **Stats strip:** Battles, ISK we destroyed "of" all ISK, and Largest.
- [ ] **Largest battles** headline cards (from the Headliners board): date, tier, ISK we destroyed, systems, pilots,
      the blue and red ratio, our logos against theirs, tags, and BR ≈.
- [ ] **Filters:** Show, Size and With chips, Clear filters, and a System select. On phones they go in a Filters
      sheet with counts.
- [ ] **Sort:** Newest first, Biggest ISK, Most pilots.
- [ ] **List:** grouped by day, with the day's ISK sum.
  - Each battle is a header row: time, first system and the others, tier, X v Y pilots (blue ours, red theirs),
    our logos against theirs, tags, ISK we destroyed, BR ≈, and Report for report battles.
  - Its system rows sit indented under it: time, `└ system`, ISK ours, and BR ≈ (per-hour links).
  - Expand/collapse on the header.
  - Third-party battles carry "Not us · doesn't count", dimmed, and the "next to our fight" line with our logos
    when `near_battle` is set.
- [ ] **ISK cell:** shows ISK we destroyed. Its tooltip shows everything lost there, both sides.
- [ ] **Footer:** "{count} battles · {isk} we destroyed", infinite paging as today (`next_url`), and the empty
      state "No battles match these filters" with Clear filters.
- [ ] **Coordinators:** Add battle report and Remove keep working as today.
- [ ] The overview's `CampaignBattleCard` (in `campaign_war_component.astro`) shows ISK we destroyed and the same
      tags, so the Overview and Battles tabs agree.

### Task 10: Compact and Advanced views

- [ ] **Compact:** one line per battle (time, system and others, tier, `o v h`, short tags Not us, Undisclosed,
      Mixed and NPSI, ISK, BR ≈), with the same system rows on expand and a third-party summary line per day
      (`tpLine` / `tpAction` in the design).
- [ ] **Advanced:** the Default list plus the day strip (DayStrip board): ISK per day as bars, ours and third
      parties, "All days", and picking a day filters the list (`day=`).
- [ ] The chosen view is kept in the URL (`view=`), so links and reloads keep it.

### Task 11: Dialogs and copy

- [ ] **"How we count battles"** replaces `CampaignCountingExplainer.astro`'s battle copy:
  - Our battles: our pilots are on the killmails, and only these count toward the war.
  - Third parties: battles in the same systems without us, listed, not counted.
  - Pilots: blue is our side, red is theirs.
  - ISK we destroyed: ships our side killed; hover a number to see everything lost there.
  - Mixed sides.
  - Where: Providence and Catch, plus any system with a campaign structure, such as Kamela. Read the
    campaign's areas from the API; don't hard-code them.
  - When: public from `start_at`, with Undisclosed phase.
  - Links: BR ≈ is br.evetools, one system from the hour the fighting started.
  - Drop the "Battle →" line until #3570 ships.
- [ ] **Mixed sides dialog:** the design's copy, with "Our battle page shows who shot whom" removed until #3570
      ships.
- [ ] **Sides unknown dialog**, for reports.
- [ ] **BR ≈ chooser:** when a battle has more than one system or hour, list each with its hour.
- [ ] Every new string goes in `i18n/ui.ts`.

### Task 12: Phone

- [ ] The Phone board at 390px:
  - Stats in a 2-up grid.
  - Filters in a sheet.
  - Battle header in two lines.
  - Logos and system rows behind expand.
  - Tap targets at least 44px.

### Task 13: End-to-end tests

Add tests in `testing/e2e/specs` against seeded battles:

- [ ] Battles group by day, and system rows sit under their battle.
- [ ] Each filter and the sort change the list and the stats.
- [ ] The view switch keeps filters; the day strip filters in Advanced.
- [ ] The Mixed sides, Sides unknown and How we count dialogs open and close by keyboard.
- [ ] A third-party battle next to ours shows the near line.
- [ ] At 390px the Filters sheet works and nothing overflows.

## Seed data

- [ ] Extend the campaigns fixture or developer seeding (`docs/developer_data_seeding.md`) with:
  - a three-way battle;
  - a pre-start report;
  - a report with unknown sides;
  - a third-party battle overlapping ours;
  - a battle in a Catch system;
  - a multi-hour system.

  The e2e tests and local review use it.

## Reviews and pull request

Run each review on the final diff, then paste its result into the pull request template:

- [ ] `backend-review`.
- [ ] `architecture-review`, because the pull request adds a migration, an ESI call (Task 3), a Celery path,
      cached aggregates and a new endpoint. Run it in a subagent on this plan before building, and again on the
      diff. A pattern `docs/architecture/patterns.md` doesn't list needs a person's justification, recorded
      from them.
- [ ] `frontend-review`.
- [ ] `usability-review` at 390px and desktop.
- [ ] **Rust component library:** any new shared component, prop, variant or token needs a person's
      justification and GitHub handle in the pull request. Likely candidates: a pilots ratio bar, a tag variant
      for Mixed sides or Undisclosed, and a day-strip chart. Ask before writing; never fill it in for them.
- [ ] **Test plan:** list each behaviour above with its test (`verify-feature` skill).
- [ ] `python3 scripts/ci_local.py --e2e` passes.
- [ ] **Docs:** update `backend/campaigns/README.md` (battles, sides, ISK we destroyed, links) and this plan's
      status line. Note any deviations in the pull request.

## Later (not in this pull request)

- When [#3570](https://github.com/minmatarfleet/minmatar.org/issues/3570) ships: each battle gets a `/brs/<identifier>`.
  "Battle →" becomes the main link, BR ≈ the secondary one, and the dialogs get the "who shot whom" line back.
