# Fleet Schedule filters: what changed, and what it builds on

Status: approved design, not built yet ([#4075](https://github.com/minmatarfleet/minmatar.org/issues/4075)). The screens are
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

## What the site has to build on, and what it lacks

- `FleetSchedule.astro` draws the row with `ChipGroup` and `FilterChip`, and `FleetTypeFlag` is the icon. None of them has to change.
- `helpers/fetching/fleet_schedule.ts` looks up the pilot's groups only for `?host=mine`. The row needs them on every load.
- `UpcomingFleetsUpdater` refreshes the list every four minutes and sends only `host` along, so a picked type is lost today. The picks
  have to be in the address.
- **Not drawn:** the place menu open, and two kinds picked together.
