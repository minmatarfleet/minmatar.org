# Cancelled fleets: what changes, and what it builds on

Status: approved design, not built yet ([#4230](https://github.com/minmatarfleet/minmatar.org/issues/4230)). The screens are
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
- It is remembered in the browser. Drop the ids that are no longer in the list each time it is saved. A fleet that is restored comes
  off the list of seen ones, so a second cancel shows again.
- The API keeps a cancelled fleet until its start time, and for at least 24 hours.

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| The link | `Button` `tertiary`, small, no side padding, on the left edge of the list | The same, 44 high |
| Last row to the link | 40 | 36 |
| Cancelled rows | No change | No change |

## What it builds on

- `FleetSchedule.astro`: `passes(row)` and `count(kind)` decide what shows, so both have to ask whether the row is hidden.
- `schedule_filters` in `helpers/fleet_hosts.ts` picks the buttons on the server, where nobody knows what was seen. The prototype
  hides the empty ones in the page.
- `CANCELLED_SHOWN_FOR` in `backend/fleets/endpoints/catalog/get_v3_fleets.py` is the 24 hours.
- `DeploymentUpdate.astro` and `CampaignNotice.astro` already remember what a pilot has closed in `localStorage`.
