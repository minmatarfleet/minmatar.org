# Jump planner

One capital ship, one move: which stops, when to jump, where it can dock and what died there (issue #3877). It is at `/universe/jump-planner/`, reached from Universe, for anyone with `structures.view`. Asking other pilots for cynos comes in a second pull request of the same issue.

## What pilots see

- **The ship**, from their characters' assets, with where it is. "A ship I don't own yet" tries one on, with jump skills at level V.
- **Where to, when and how much fatigue.** Fatigue comes from EVE when the pilot shares it (the Desktop group on "Add character"), otherwise they type it: `40`, `1:20`, `1 h 20`.
- **Up to three plans**: straight through, a rest at the one stop where it helps most, a rest at every stop. With fatigue left over they can also leave later or rest first.
- **The stops**, each with its red timer, dock and capitals lost in 30 days. A stop opens into its stations, cyno ships lost by EVE time, who kills there, and the other systems that could be the stop instead. Every change plans the whole route again, because one stop moves every timer after it.

## The rules

| | |
| --- | --- |
| Red timer | The longer of 1 minute plus 1 per light year, and a tenth of the fatigue. At most 30 minutes |
| Fatigue | The longer of 10 minutes times (1 + light years), and the fatigue so far times (1 + light years). At most 5 hours. Jump freighters and the Rorqual count a tenth of the distance |
| Resting | Until 10 minutes of fatigue are left: a jump sets at least that much, so waiting longer gains nothing |
| Range and fuel | The ship's own from the SDE, with the pilot's Jump Drive Calibration, Jump Fuel Conservation and Jump Freighters. Level V when we don't know the skills, and the page says so |
| The route | Fewest jumps, then stops where the ship can dock, then the shortest. Never highsec, Pochven or wormholes |
| Stations | Closed when the Amarr hold the system and it isn't frontline. The types that kick capitals out are the freight ones (`FreightBlockedStationType`) |
| Frontline | A held system next to one the other side holds, by stargate. Worked out from the hourly contested snapshots |
| Structures | Ours, and those in the structure browser that let the pilot in. Fortizar, Keepstar and Sotiyo for capitals, a Tatara too for a Rorqual, any for a jump freighter, only a Keepstar for supercarriers and titans. They stay open whoever holds the system. Structures that pilots only reported are never offered |
| Can't undock | The ship sits in a station of an Amarr-held system behind the front |
| Losses | The killmail feed's last 30 days: capitals, and force recons and black ops as cyno ships. The feed watches some systems only, so 0 means "none seen" |

Everyone is treated as Minmatar militia: Amarr-held stations are closed to them.

## How it works

- `backend/universe/jump/` has the rules: `starmap.py` reads systems, gates, stations and ships from the SDE file once per process, `routing.py` finds the way, `timers.py` the plans, `docking.py`, `warzone.py`, `losses.py` and `pilot.py` what is known about each. `plan.py` puts them together. Nothing is stored.
- `GET /api/universe/jump-planner/ships` lists the pilot's capitals, `GET /api/universe/jump-planner/route` answers with the whole route. Both answer 503 without the SDE file (`EVE_SDE_SQLITE_PATH`).
- `frontend/app/src/helpers/jump_planner.ts` reads the query and draws the map; `frontend/app/src/pages/partials/jump_planner_component.astro` renders the block again on each change. What was picked is in the address, so a plan can be shared: the other pilot sees the systems, not the first one's ship.
- The ESI reads are in [external-limits.md](../architecture/external-limits.md).
