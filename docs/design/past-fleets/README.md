# Fleet history: what changed, and how it is built up

Status: approved design, not built yet ([#4017](https://github.com/minmatarfleet/minmatar.org/issues/4017)). The screens are
the images in this folder, with made-up pilots, fleets and numbers. They are captures of a prototype on the site's own code.

It was approved in the first round. The ask was to clean up the list, and to stop showing ISK destroyed on fleets that only mine.

## What each fleet shows

| Fleet | Result on desktop | On a phone |
| --- | --- | --- |
| Mining (tracks mining) | m³ mined, its top three ores as icons, ISK value | m³ over ISK value |
| Any other, with kills or losses | ISK destroyed and ISK lost over the blue and red bar | Destroyed over lost, no bar |
| Nothing to show | A dash | A dash |

Ships lost on a mining fleet show on that fleet's own page. They are left out of this list and of its ISK totals.

**Totals** are fleets, ISK destroyed, ISK lost and m³ mined. The list opened from a mining group's page has fleets, m³ mined and
ISK value, and its rows don't repeat the group's name.

## Where the rest went

| Today | In the design |
| --- | --- |
| "Open to the alliance" and "Members only" tags | Gone. They matter before a fleet, not after it |
| Group chip | Plain text after the FC |
| AAR tag, fleet type corner on the portrait | Gone |
| "x% efficient, n ships killed, n lost" and the ISK efficiency total | Gone. The bar says it |
| "Probably left on" warning | A hover on the length |
| Dashed box of fleets that never started tracking | A quiet link at the foot |
| "EVE" on every row, count under the title | "EVE time" as the column's heading; the count is the first total |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Columns | 112, 40, the rest, 80, 104, 272, with 16 between | portrait 40, the rest, result |
| Row | at least 76 high, padding 12 and 24 | at least 68 high, padding 12 and 16 |
| Title of a fleet | one line | up to two lines |
| Ore icons and bar | 24, and 6 high | not shown, like length and characters |
| Totals | one line, padding 16 and 24, numbers 32 | two by two, or three across for one group |
| Between sections, and tabs to content | 24 | 24 |

The result column is 272 wide so that "ISK destroyed" and "ISK lost" can't run into the characters column, as their headings do
today. The title, tabs and page edge follow [the standard layouts](../page-layouts/README.md).

## What the site has to build on, and what it lacks

- **The mining numbers exist** for each fleet's Mining tab (`fleet_mining_results` in `backend/fleets/helpers/mining.py`).
  `backend/fleets/endpoints/metrics/get_fleet_results.py` returns kills only. It needs the same numbers as the tab, loaded for
  the whole list at once.
- **Members-only fleets** are left out of that endpoint, so today the list has no result or character count for them. People who
  can see the fleet need both. Return fleet totals only, never pilots: the Mining tab hides some names.
- **The result can still grow** for about 11 minutes after a mining fleet ends, until its last reading.
- **Another page uses this list:** `FleetHistoryList` is also a campaign's Fleets tab.
- **Screen readers** need "ISK destroyed" and "ISK lost" in words, and the names of the ores.
- **Not drawn:** a mining fleet that is still being read, and a way to see which fleets have an after action report.
