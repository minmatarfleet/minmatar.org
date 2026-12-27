# Timers page: what changed, and how it is built up

Status: approved and built ([#4050](https://github.com/minmatarfleet/minmatar.org/issues/4050)). The screens are
the images in this folder. They are captures of a prototype on the site's own code. Every system, structure, owner, campaign and
time in them is made up, because the live timers are for members only.

## How it got here

The first boards had three ideas: timers grouped by place, picture cards, and a timeline of the night. All three were turned down
for simple rows, one for each timer, with more care in how they look. Then, in this order: the place on the first line, EVE time
only, the owner's logo on the picture and smaller, and the timers that are active now.

## What a row shows

| Part | What |
| --- | --- |
| Picture | The structure's render, bleeding off the left edge. The owner's logo at its bottom left, none when the owner is unknown |
| First line | System and planet for a Skyhook, the system for the rest |
| Second line | Name, type, kind of timer. "Defend" in blue first when it is ours. On phones: the name, and the kind only when it isn't the final timer |
| EVE time | Local time on hover. On phones it is in the opened row |
| Countdown | Minutes and seconds while active, hours and minutes up to 48 hours, then days and hours |

**Active now** is a section above the days, soonest to repair first, and counts down to the repair. It is hidden when nothing is
active. Then the next timer is the one tall gold row, so the page always has one thing to look at first.

## The Timers tab of a campaign

It stays, and has the same rows, sections and countdowns (`campaign.webp`). What differs:

- An opened row doesn't name the campaign.
- Search, the three filters, the Upcoming, Past and All switch, sorting and pages are gone. Past timers is the link at the foot, for
  this campaign only.
- The heading, the line under it and the count are gone. The tab is the heading.
- Add timer is level with the campaign's title, only while this tab is open, and in the bottom bar on phones. "Today" in
  the picture is from before the campaign page moved to the shared layout, which took the dates out of the header.
- Everyone in the campaign can add a timer here, allies too, as today.

## Where the rest went

| Today | In the design |
| --- | --- |
| Search, All and Next 24 h, the count line | Gone. The days do the sorting |
| Campaign column | In the opened row. Nearly every row had the same one |
| Arrows for the stage | Words: "Final timer", "Armor timer", "Anchoring" |
| Done timers | Past timers, a quiet link at the foot |
| Manage structures | Manage timers, a quiet link at the foot |
| The older page, `/intel/timers/active/` | Replaced by this one. Its address leads here. History, Manage and Add timer stay |
| Add timer beside the search | Level with the title. In the bottom bar on phones |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Columns | picture 152, the rest, EVE time 80, countdown 172, arrow 12, with 24 between | picture 84, the rest, countdown, with 12 between |
| Row | at least 80 high, 112 when active or next | at least 72 high, 88 when active or next |
| Between rows, and between days | 4 and 40 | 2 and 24 |
| Place | Montserrat 17, 20 on a tall row | 15, 16 on a tall row |
| Countdown | Norwester 30, 36 on a tall row, with small grey units | 20, 24 on a tall row |
| Logo | 24, on a soft dark spot so it shows on any picture | 20 |
| Fill | #171717, no border. Gold (`--fleet-yellow`) only on the active or next countdown | the same, edge to edge |

A Skyhook is tall and thin, so its picture is a small sharp copy over a large blurred one. The other renders fill the space.

## How it is built

- **The rows:** `TimerBoard.astro` and `TimerBoardRow.astro` in `frontend/app/src/components/blocks/`. `src/helpers/timer_board.ts` sorts
  them into sections, and its Alpine members tick, move a row to Active now when it comes out, and take it away once repaired.
- **Two endpoints feed them:** `list_timers` in `backend/universe/router.py`, and the campaign's own in
  `backend/campaigns/endpoints/get_timers.py`. The order, the owner's logo and "ours" are shared in `backend/structures/timer_board.py`.
- **When a structure repairs** is in `backend/structures/repair_window.py`. A Skyhook repairs after 15 minutes. **Customs offices,
  starbases and Mercenary Dens aren't confirmed.** Such a row stays on top for an hour, but says "Unknown" under "Repairs in" (`repair_known`), after the rows with a countdown.
- **The planet is only in a Skyhook's name,** and older timers don't have it. Those show the system.
- **An owner has a logo only when the site knows the name.** A timer holds the name a pilot pasted, not an id.
- **`/universe/#timer-12`** opens that timer's row. "Already reported" in Add timer links to it. A campaign's tab has the same.
- **Verify and duplicates** are in Manage timers. Copy every timer is gone: each row has Copy timer.
- **The title, tabs and bottom bar** follow [the standard layouts](../page-layouts/README.md). Add timer follows its tab with
  `src/helpers/tab_button.ts`.
