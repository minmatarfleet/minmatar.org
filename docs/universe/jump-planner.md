# Jump planner

One capital ship, one move: which stops, when to jump, where it can dock and what died there (issue #3877). It is a page under Universe (`/universe/jump-planner/`), for anyone with `structures.view`. Its address keeps the whole choice, so links and Discord messages open the same plan. Until January 2027 it was a tab (`/universe/#jumps`); those links still open it.

## What pilots see

- **The ship**, from their characters' assets, with where it is. "A ship I don't own yet" tries one on, with jump skills at level V.
- **Where to, when and how much fatigue.** Fatigue comes from EVE when the pilot shares it (the Desktop group on "Add character"), otherwise they type it: `40`, `1:20`, `1 h 20`.
- **Up to three plans**: straight through, a rest at the one stop where it helps most, a rest at every stop. With fatigue left over they can also leave later or rest first.
- **The stops**, each with its red timer, dock and capitals lost in 30 days. A stop's name lists every system that could be the stop instead, and picking one takes its place at once. The row opens into its stations, cyno ships lost by EVE time and who kills there. Every change plans the whole route again, because one stop moves every timer after it.

- **Cyno pilots**: how many people could be asked at each stop, and in the list behind a stop's name. Never who, or where from.
- **Ask for cynos** (`jumps.ask_cynos`: Dreads, Faxes and Fleet Commanders): pick the stops, and everyone who could light there gets a Discord message with who asks, the ship, the system and the time. The first to press "I'll light it" has it, the asker is told, and the stop shows their name. "Take back the ask" tells only who said yes.
- **Light cynos for others**: which of your pilots may be asked. All are off until you switch them on.
- **Tell me when it can undock**, for a ship stuck in an Amarr-held station: one Discord message when the system opens.

## The rules

| | |
| --- | --- |
| Red timer | The longer of 1 minute plus 1 per light year, and a tenth of the fatigue. At most 30 minutes |
| Fatigue | The longer of 10 minutes times (1 + light years), and the fatigue so far times (1 + light years). At most 5 hours. Jump freighters and the Rorqual count a tenth of the distance |
| Resting | Until 10 minutes of fatigue are left: a jump sets at least that much, so waiting longer gains nothing |
| Range and fuel | The ship's own from the SDE, with the pilot's Jump Drive Calibration, Jump Fuel Conservation and Jump Freighters. Level V when we don't know the skills, and the page says so |
| The route | Fewest jumps, then the fewest stops where the ship can't dock (however long the detour), then the shortest. Never highsec, Pochven or wormholes |
| Stations | Closed when the Amarr hold the system and it isn't frontline. The types that kick capitals out are the freight ones (`FreightBlockedStationType`) |
| Frontline | A held system next to one the other side holds, by stargate. Worked out from the hourly contested snapshots. |
| Structures | Ours, and those in the structure browser that let the pilot in. Fortizar, Keepstar and Sotiyo for capitals, a Tatara too for a Rorqual, any for a jump freighter, only a Keepstar for supercarriers and titans. They stay open whoever holds the system. Structures that pilots only reported are never offered |
| Can't undock | The ship sits in a station of an Amarr-held system behind the front |
| Cyno pilots | People, not characters: a character switched on, Cynosural Field Theory, and a force recon, black ops or heavy interdictor in the system. Haulers, blockade runners and deep space transports too for jump freighters and the Rorqual. Only people who still have the planner, linked Discord and didn't mute the message. Never the asker |
| An ask | At most 15 people a stop, 60 messages in all, and 6 asks an hour. One open ask each: asking for another route takes the old one back, and pressing Send twice asks nobody twice. A cyno is over 30 minutes after its time, the ask with its last one. Deleted after 30 days |
| An answer | Can be changed. A yes that becomes a no opens the stop again, tells the asker, and asks again whoever said yes too late. A no is only counted |
| Losses | The killmail feed's last 30 days: capitals, and force recons and black ops as cyno ships. The feed watches some systems only, so 0 means "none seen" |

Everyone is treated as Minmatar militia: Amarr-held stations are closed to them.

## How it works

- `backend/universe/jump/` has the rules: `starmap.py` reads systems, gates, stations and ships from `backend/universe/fixtures/star_map.json` once per process, `routing.py` finds the way, `timers.py` the plans, `docking.py`, `warzone.py`, `losses.py` and `pilot.py` what is known about each. `plan.py` puts them together. `cynos.py` finds who can light, `asks.py` asks and takes the answers, `undock.py` watches stuck ships; `backend/universe/models.py` is all that is stored.
- `GET /api/universe/jump-planner/ships` lists the pilot's capitals, `GET /api/universe/jump-planner/route` answers with the whole route. Both answer 503 without the star map (`JUMP_STAR_MAP_PATH`). `POST` and `DELETE /asks`, `/cyno-pilots` and `/undock-watches` are the rest; an ask plans the route again on the server, so the times in the messages are its own.
- The messages are notification types (`backend/notifications/types/jumps.py`). The buttons' answers come back through the bot and `on_answer` ([notifications](../notifications/README.md)).
- `universe.tasks.tell_undock_watchers` runs hourly at minute 57, after the warzone is read at 50. Without a reading it says nothing.
- `frontend/app/src/helpers/jump_planner.ts` reads the query and draws the map; `frontend/app/src/pages/partials/jump_planner_component.astro` renders the block again on each change. What was picked is in the address, so a plan can be shared: the other pilot sees the systems, not the first one's ship.
- The ESI reads are in [external-limits.md](../architecture/external-limits.md).

## Refresh the star map

The map is a file in the repository, not the SDE on the host, so production plans on what the tests check: `backend/universe/tests/test_starmap.py` flies an Archon from Assah to Amamake on it. After an expansion that moves systems, gates, stations or jump ranges, download Fuzzwork's `latest-sqlite.db.gz` ([where](../frontend-sde.md)), unpack it, and run this from `backend/`. Commit the result.

```bash
pipenv run python manage.py export_star_map --sde latest-sqlite.db
```
