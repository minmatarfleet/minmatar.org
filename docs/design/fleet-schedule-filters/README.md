# Fleet Schedule filters: what changed, and what it builds on

Status: built ([#4075](https://github.com/minmatarfleet/minmatar.org/issues/4075)). The screens are
the images in this folder, with made-up pilots, faces, fleets and places. They are captures of a prototype on the site's own code.

It was approved in the first round. The ask was that two rows of filters looked odd.

## Where everything went

| Today | In the design |
| --- | --- |
| Two rows, each with an All | One row with one All |
| Strategic, Non strategic, Training, NPSI, faded at 0 | The same buttons and icons, only when the list has that kind |
| Tribe fleets | A kind of its own: a tribe fleet no longer counts under its type as well |
| Alliance | Gone. Several kinds can be picked, and alliance fleets are every kind except Tribe fleets |
| My groups | Only when it would show something other than Tribe fleets |
| A third set of buttons for the form-up place | A menu at the right end, only when the list has more than one place |
| All counts the "Up next" fleet | Each number counts the rows below |
| The first row changes "Up next" | "Up next" stays the same |

With one kind of fleet and one place there is no row at all.

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Buttons and menu | 36 high, all the same (29 and 34 today) | 44 high |
| Type icon | 18 (22 today, which made those buttons taller) | 18 |
| Row to the list, and "Up next" to the row | 24 below, 40 above | 24 below |
| Too many to fit | Doesn't happen: all seven and the menu fit at 1440 | The row scrolls sideways and fades at the edge, menu last |

## How it is built

- `schedule_filters` in `helpers/fleet_hosts.ts` decides which buttons there are and what an old `?host=` link means.
- `FleetSchedule.astro` draws the row with `ChipGroup`, `FilterChip` and `Select`, and filters the rows in the page.
- `helpers/fetching/fleet_schedule.ts` looks up the pilot's groups on every load, only for the tribe fleets in the list.
- The picks are in the address (`?kind=training&kind=tribe&place=…`), so the four-minute refresh and a shared link keep them.
- With a place picked, the numbers count that place. A kind and a place that leave nothing together clear each other, so
  the list is never empty.
- On phones the row opens scrolled to the first pick.
