# Jump planner: what changed, and how it is built up

Status: approved design; the routes are built ([jump-planner.md](../../universe/jump-planner.md)), asking for cynos is not yet ([#3877](https://github.com/minmatarfleet/minmatar.org/issues/3877)). The screens are the
images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number.

The system names, route, distances, pilots, losses and cyno counts are made up. The two alliances are real, and their numbers are not.

One pilot plans the move of one capital ship: which systems to stop in, how long the red timer is at each, where the ship can
dock, who hunts there, and who could light the cyno. It is a page of its own under **Universe**.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Stops | Loose text in each row | A line joining the stops, then arrive, red timer, jump, dock, capitals lost, cyno pilots | It reads in the order of the trip |
| Red timer | A figure | A figure and a bar out of 30 minutes | The long wait stands out |
| Losses | Different ship types in different rows | Capitals lost in 30 days, in every row | Rows can be compared |
| Light years | On the map and in the table | On the map only | Shown once |
| Other stops | Two or three suggestions | Every system in range, in one list and marked on the map | Pilots choose their own route |
| A pilot who already has fatigue | Rest on the way | Leave later, or rest before the first jump | The first jump multiplies the fatigue, so resting after it gains little |

## Structure

**The route.** On the left: the ship and its pilot, where to, when, the fatigue now, and up to three plans with the time each takes,
the last red timer and the fatigue at the end. On the right: the map, with who holds the warzone systems. Below: one row for each
stop. A row opens to show when cyno ships die there, who kills there, the stations, and other systems in range.

**Another stop.** An opened stop marks every system in range on the map and lists the best three. "See all" lists every system in
range of both the stop before and the stop after: light years in and on, red timer, dock, capitals lost and cyno pilots. The ones
that let the ship dock come first. Picking one swaps the stop, and the timers, fuel and plans are worked out again.

**Asking for cynos.** "Ask for cynos" lists the stops and how many pilots could light one. Each of them gets a Discord message with
the system and the time, never the rest of the route. The table shows a name once someone says yes. "Light cynos for others" is where
pilots choose which of their characters can be asked.

**Awkward cases.** Fatigue left over, fatigue we can't read, a ship stuck in an Amarr-held station, a supercarrier with nowhere to
dock, a jump freighter, and a pilot with no capital.

**Phone.** The same parts in a different structure:

| Desktop | Phone |
| --- | --- |
| Ship and plans beside the map | Ship, map, then plans, at full width |
| A row with eight columns | Name and arrival, then a short line for each fact |
| Stops with nothing lost say 0 | The line is left out |
| "Ask for cynos" under the plans | At the bottom of the screen |
| Dialogs in the middle | Sheets from the bottom |

## Style

- Red is for the red timer, Amarr-held systems, losses and stations that don't let the ship in. Blue is for Minmatar-held systems.
- The chosen plan and the route are fleet yellow. "Ask for cynos" is the only red button.
- The page margin is 16 on a phone. Every panel on desktop shares the edges of the panel above it.

## Timer and fuel rules

- Red timer in minutes: the larger of 1 + light years and a tenth of the fatigue before the jump, up to 30.
- Fatigue in minutes: the larger of 10 x (1 + light years) and the old fatigue x (1 + light years), up to 5 hours.
- Jump freighters count a tenth of the distance.
- Fuel: 3,000 isotopes a light year for dreadnoughts, carriers and supercarriers, less 10% for each level of Jump Fuel Conservation.
  Jump freighters also take 10% off for each level of Jump Freighters.
- Enemy militia can't dock, tether or undock in command operations and rearguard systems, player structures included. Only a capsule
  can leave. Frontline systems are open to both sides.
- Supercarriers and titans dock only in a Keepstar.

## What the site has to build on, and what it lacks

- **Jump maths:** `backend/freight/helpers/freeform.py` has range, fuel and the shortest path. It has no timers or fatigue.
- **Stations that kick ships out:** `FreightBlockedStationType` in `backend/freight/models.py`, a list made for jump freighters.
- **Where we can dock:** `backend/structures/dock_access.py` and the structure list.
- **Who holds a system:** `FeedSystemContestedSnapshot`. ESI doesn't say which systems are frontline, so it has to be worked out from
  the stargates and who holds the neighbours.
- **Losses:** the kill feed covers only the systems it watches. "How this works" says so.
- **Fatigue:** only pilots who gave the desktop app its access share it. Everyone else types it in.
- **Missing:** pilots choosing to light cynos, the ask and its answers, and "Tell me when it can undock".
