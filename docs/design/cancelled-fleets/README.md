# Cancelled fleets: what changes, and what it builds on

Status: built ([#4230](https://github.com/minmatarfleet/minmatar.org/issues/4230)). The screens are
the images in this folder: the site's own code with made-up pilots, faces, fleets and places.

It was approved in the first round. The ask was that a cancelled fleet leaves the list once a pilot has seen it, with a way to show
them all.

## What happens

| When | Today | In the design |
| --- | --- | --- |
| First visit after a cancel | Struck through, with a Cancelled tag | The same |
| Every visit after that | The same row, for 24 hours | Gone. "Show 3 cancelled fleets" is under the list |
| After pressing it | Not available | The rows are back in their place by day, and the link says "Hide cancelled fleets" |
| Only seen cancelled fleets left | A list of struck-through rows | The usual "No fleets scheduled", with the link under it |
| A pilot who hasn't looked for a day | Never sees it | Sees it once, up to its start time |

## The rules

- Seen means that the cancelled row was on screen, or the fleet's page was opened after it was cancelled.
- A row stays for the whole visit. The refresh every 240 seconds isn't a new visit.
- Hidden fleets count nowhere: not in All, not in a kind, not in the places. A filter or a day with nothing left isn't shown, and
  with one kind left there is no row of filters.
- It is remembered in the browser, as the fleet and when it was cancelled, so a second cancel shows again. Ones that have left the
  list are dropped on the next visit.
- The number in "Show 3 cancelled fleets" is what pressing it brings back: with a filter picked, only the fleets that match it.
- The API keeps a cancelled fleet until its start time, and for at least 24 hours.

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| The link | `Button` `tertiary`, small, no side padding, on the left edge of the list | The same, 44 high |
| Last row to the link | 40 | 36 |
| Cancelled rows | No change | No change |

## How it is built

- `helpers/cancelled_fleets.ts` keeps what was seen, in `localStorage`, for the list and for the fleet's own page (`FleetDetails.astro`).
- `FleetSchedule.astro` hides the rows and works out which filters are left: the server sends them all, since only the browser
  knows what was seen.
- The state of a visit, `cancelled_visit`, is on the page (`pages/fleets/upcoming.astro`), so the refresh doesn't start a new one.
- `CANCELLED_SHOWN_FOR` in `backend/fleets/endpoints/catalog/get_v3_fleets.py` is the 24 hours. The desktop app reads the same
  list, so a cancelled fleet stays there, tagged, until its start time too.
