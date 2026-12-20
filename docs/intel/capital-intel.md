# Capital intel: design

Status: current. Page for fleet commanders and intel scouts showing the capital pilots of tracked alliances.

## Intent
FCs need to know how many capital pilots a target alliance can field, what they fly and whether they still play.
This brings cap-track's function into minmatar.org, visible to FCs only.

## Goals
- A background job gathers capital data for every target alliance and keeps it current.
- Pilots are tracked as characters. Once seen they are kept, even after they change alliance.
- "Active" means activity in any ship, because an active player could field a capital.

## Non-goals
- No fleet or login tracking: killmails only, so every count is a minimum.
- No tracking of our own alliance.
- No hand-made coalitions: existing intel blocs group the alliances.

## Approaches
- **A (chosen): own capital history from zKillboard.** Complete and durable; needs new tables and a job.
- B: only the site's killmail feed. No new calls, but 30 days and watched systems only; badly undercounts.
- C: upload cap-track results. Least work; stale unless someone runs it by hand.

## Data (new tables in `intel`)
- **CapitalTarget:** alliance id and name, added by, active flag, backfill cursor, last synced.
  Removing a target stops its sync and keeps its pilots.
- **CapitalPilot:** character id and name, current corporation and alliance, last capital sighting, last active month, activity checked at, history read at.
- **CapitalSighting:** pilot, killmail id, hull type, time, kill or loss, alliance at the time.
  Unique per pilot and killmail.

Capital means `CAPITAL_SHIP_GROUPS` (feed/constants.py): in practice six classes, dreads, lancer dreads,
carriers, FAX, supers and titans. Rorquals and jump freighters don't count.

## The job (the intel queue, existing `AppTask`, `exclusive`, runs in time-boxed chunks and resumes)
1. **Alliance history.** For each target,
   `kills/allianceID/<id>/groupID/<g>/year/<y>/month/<m>/page/<n>/` and the same under the losses path, from the
   alliance's founding date (not before 2016). Tested: both return only mails where the alliance flew that class.
   Every character flying a capital while in that alliance is recorded. All pages are read, up to 50 per
   listing (10,000 killmails); the log says when one is cut off.
   zKill returns full killmails, so no ESI killmail calls.
2. **Pilot history, once per new pilot.** `kills/characterID/<id>/groupID/<g>/` (newest page) for the six
   classes. Tested: returns mails where the pilot flew that class. Finds hulls flown in earlier alliances.
   Classes the pilot lost come from the `shipsLost` figures in step 3, with no extra calls.
3. **Activity.** `stats/characterID/<id>/` once a week per pilot: monthly kills and losses in any ship.
4. **Affiliation.** ESI bulk affiliation (1000 per call) once a day. Own columns, because the feed's refresh
   handles only 150 per run and would be crowded out.
5. **Increment.** Daily, every month from the one before the last sync (from the current one when the run before stopped
   right after finishing the previous month; when that could also be a full run on the 1st, the current month is read
   first and the previous one after it), oldest first and saved month by month, so a
   gap (an outage, a removed and re-added target) is filled without reading the whole history again.

History gets half of each run, so the pilot reads carry on during a long backfill; it takes whatever they leave.

Steps 2 and 3 run for pilots now in a tracked alliance. Pilots who moved on keep their activity checked monthly,
with whatever time is left.

All zKill calls go through `feed/helpers/zkill_client.py`, one at a time, 2.2 s apart. A failure keeps what was
read and retries on the next run. A refused or failed answer for one pilot sets them aside for a day, so it can't hold
up the rest; a failed month is tried again next run; three failures in a row end the run. A 403 or 429 (zKill
limiting us) ends the run at once. Run time per chunk is capped so affiliation investigations still get the queue.

### Load (estimates, large alliance with 600 capital pilots)
| Step | Requests | Time at best |
|---|---|---|
| Alliance history, once | about 1,450 for 10 years | 53 min |
| Pilot history, once | about 3,600 | 2 h 12 min |
| Activity, weekly | about 600 | 22 min |
| Increment, daily | about 24 | 1 min |

zKill can be slow: one test query timed out and a retry got a 503. Real times will be longer.

## Active filter
Active: at least one kill or loss in any ship in the last 180 days (cap-track's current window), counted by
calendar month because that is what zKill gives. Pending: not checked yet. Inactive: otherwise.

Counts are characters, not players: one person with three capital alts counts three times. The page says so.

## Page: Intel > Capital intel
- **Overview:** one row per target alliance, sorted by bloc: active, pilots, count per hull class, peak time zone. A target still loading is marked as partial.
- **Alliance:** pilot list (name, corporation, hulls, last capital sighting, last active, time zone), filters for
  status, hull class, time zone and last capital sighting (any, 12 months), search, CSV export. A "Moved on" filter shows pilots who left, with their
  current alliance. They are not counted in the alliance's totals.
- **Paste check:** paste a Local list and see which are known capital pilots. Nothing is stored or shared.
- **Targets:** add or remove an alliance by name, or every alliance in an intel bloc at once, with sync progress.

### Layout

Designed as a mockup and approved before the pages were built, then restyled to match the other site pages. In
text, with made-up names:

```text
Capital intel                                    Fleet commanders and scouts only
[ Overview ] [ Local check ] [ Tracked ]
Alliance        Active  Pilots  Dread  Lancer  Carrier  FAX  Super  Titan  Time zone
Hostile One         41      96     52      11       14   20      6      2  EU
  Northern bloc
Hostile Two          7      30     12       0        3    5      0      0  US
  Still loading: counts are partial

Capital intel > Hostile One                      Fleet commanders and scouts only
Updated 2026-12-10
[All] [Active] [Inactive] [Pending] [Moved on]
[All hulls] [Dread] [Lancer] [Carrier] [FAX] [Super] [Titan]
[Any zone] [EU] [US] [AU]
[Capital seen in 12 months]
[ Search          ] [ Export CSV ]
Pilot        Corporation    Hulls         Last capital  Last active  Time zone
Pilot Alpha  Example Corp   Dread, Titan  Nov 2026      Dec 2026     EU
```

Time zone: most frequent capital sighting hour, EU 15-22, US 23-06, AU 07-14 UTC (as cap-track).

## Access
New pilot feature `intel.capitals`, tribe membership scope, default `pulse.fleet-commanders` and `intel.scouts`. Checked by every
endpoint and by the page and nav gate. Superusers pass as for every feature.

## Tests
Participant extraction (victim and attacker, right alliance only), resume after a zKill failure, pilot kept
after leaving, active/inactive/pending boundaries, 403 for anyone outside Fleet Commanders and Recon (`intel.scouts`) on every endpoint. zKill and ESI are faked.

## Where it lives
The job is `backend/intel/capitals/`, scheduled every 10 minutes (`app/settings_celery.py`) and working for 5 of
them; the API is `backend/intel/endpoints/capitals/`; the pages are `frontend/app/src/pages/intel/capitals/`.
