# Retiring the Intel page: where each tool goes

Status: approved ([#4246](https://github.com/minmatarfleet/minmatar.org/issues/4246)), being built. Live: Affiliations under Universe, and Universe as cards. The screens are the images in this folder: the site's own code with invented
groups, systems, pilots and numbers, so don't use their figures to check a build.

`/intel/`, titled Tools, goes away. In the 30 days to January 1, 2027, 4 people opened it and 141 opened Universe.

## Where everything went

| On Intel today | New home |
| --- | --- |
| Structure timers | Universe, Timers (already there) |
| Moon tracking | Universe, Moons (already there) |
| Affiliations | Universe, Affiliations: the same list and group pages at a new address |
| Capital intel, one alliance | A Capitals tab on that group's Affiliations page |
| Capital intel, checking who is in Local | A scouting task on a fleet |
| Combat log analyzer | A Combat log tab on the fleet the log was shared with |
| Fitting orders | Market. The Intel card was only a link to it |

**Dropped on purpose**

- The list, by system, of moons nobody has scanned, with the scan progress (`/intel/moons/<system>`).
- Combat logs that belong to no fleet. One of the last six was.
- The table that compares alliances by capitals, the separate Local check, a log's count of events and the chart's range slider.

## Universe

- Six cards in this order: Locations, Structures, Timers, Moons, Jump planner, Affiliations. Each opens its own page, and the tabs go.
- The arrow on Universe in the breadcrumb switches between them without going back.
- A pilot sees only the cards they may open. With one card left, such as signed out, Universe opens that page directly: Locations.
- The cost is one more click for the pilots who come for Locations, which is most of them.
- Old links to a tab (`/universe/#timers`) open the matching page.

## Affiliations

- The name stays Affiliations. Everything from [round two](../affiliations/README.md) stays as it is.
- Capitals is a tab for Fleet Commanders and Recon only: active capital pilots, what they have been seen flying, each time they were scouted for a fleet, and
  the pilots, first 15 and then all.
- A group nobody tracks yet shows one button, "Track their capitals". Export CSV and Stop tracking are quiet links at the foot.

## Capitals as a scouting task

- On a fleet's Scouting tab, the Fleet Commander ticks a group under "Count their capitals", beside the places and groups they can already ask for.
- While they wait, the card shows the last count and the fleet it came from.
- Recon says where they are and pastes Local. The count is the known capital pilots found in it.
- The result stands next to the counts from earlier fleets, and is kept on the group's Capitals tab.

## Combat logs

- After sharing, the log opens as a tab on the fleet: damage done and taken, the hardest hits, the fight over time, pilots and weapons. A logistics pilot sees
  repairs in place of damage done.
- The Fleet Commander picks a pilot at the top. Only the pilot, the Fleet Commander and the SRP team can see a log, as today.
- On a phone, sharing sends the pilot a link on Discord to open on their PC, as today.

## What the build needs

- **Keep every count.** A scouting result for capitals has to be stored with its fleet, group, system, time and the pilots found. Today's Local check keeps nothing.
- **Redirects:** `/intel/` to `/universe/`, `/intel/affiliations/…` and `/intel/capitals/<id>` to the group's page, and `/intel/combatlog/<id>` to the fleet's tab.
  A log with no fleet can't be opened any more, by anyone: its old link gives the site's usual "not found" page. Nothing is deleted.
- **Pages that aren't on the cards** keep working and need an address: timer history and its manage page, and the affiliations review queue.
- **Links to change:** `pages/structures/[id].astro`, `helpers/page_tabs.ts`, `helpers/share_pages.ts`, `data/link_previews.ts`, `json/sitemap.json`,
  `json/manage_screens.json`, `SRPItem`, `FleetSrpClaim`, `FleetCombatLogCard`, `backend/referrals/pages.py` and `backend/app/admin_standards.py`.
- Update `docs/intel/capital-intel.md`, `docs/intel/affiliations.md` and `docs/fleets/scouting.md`.
