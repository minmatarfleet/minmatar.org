# Fleet seats: what changes, and what it builds on

Status: approved, built ([#4201](https://github.com/minmatarfleet/minmatar.org/issues/4201)); how it works is in
[private-fleets.md](../../fleets/private-fleets.md#seats). The screens are the images in this folder.
The fleet, pilots, places and all figures are made up, so don't use them to check a build.

An FC opens a fleet's Invites tab to get the ships the fleet needs.

It was approved in the first round. The ask began as "lacking some design quality" and misaligned parts. The second message had the real
one: no way to fill the seats, by who is likely to come and where their ships are.

## Built differently

- The list of who owns which ship, with the picks, is for Strategic FCs only. Other FCs get the cards, the answers and Invite others.
- The search is on the left and says "Search", as in #4196.
- A fleet without seats keeps Invite others and its list of invited pilots under the start screen.

## Where everything went

| Today | New place |
| --- | --- |
| Ship targets, shown twice on the tab | One row of cards with ship art |
| "3 needed" | "0 of 3" on the card |
| Total signed up on all targets | Gone on desktop, in the bottom bar on phones |
| Ships signed up on no target | One line under the cards: "Also signed up 2 Rifter, 1 Stabber" |
| Add line, the pencil | The plus card, the pencil on each card |
| Find pilots, up to 50, all ticked | The list under the open card, nothing ticked, no limit |
| Invite a pilot field | Find a pilot, which searches the list |
| Invite pilots | Invite others, with the same three ways to pick, timezone and note |
| Answer totals and the coloured bar | Filters with a count: In, Sitting out, No answer, Not delivered |
| Invited as | Seat |
| Copy fleet link | Copy link, on the row of an invite that wasn't delivered |
| Re-ping and Opened | Stay on private fleets, not drawn |

## Picking

- The card that misses the most is open on arrival. Picks stay when another card opens, and all go out in one send.
- Order: chance of coming, then ship at the form-up, then last flown.
- The quick picks are 10, 20 and the number whose chances add up to the open seats. When that number is 10 or less, it is the only one.
- Pilots who can't be invited come last, dimmed, with the reason in place of the numbers.
- `HullUse.can_fly` is empty when we haven't read a pilot's skills. Leave out only those who can't fly the ship.

## Chance of coming

- For every past invite, count the fleets that pilot flew within two hours of the same time of day in the 60 days before, and whether they
  joined the fleet they were invited to, in any ship. Group the counts, and each group's share is its chance.
- In a check on past invites, fleets at the same time of day separated pilots better than all their fleets did.
- Shown as "7 in 10", never as a percentage. The rule is behind the column's title.
- Only people who can send invites for the fleet get it. The server leaves it out for everyone else.
- It doesn't know if a pilot is on leave or asked for that one ship. Look at it again once the invites keep the ship.

## Sizes

| Element | Desktop | Phone |
| --- | --- | --- |
| Ship card | 4 in a row and a 64 wide plus, 176 high, 16 apart | 2 in a row, 112 high, 8 apart |
| More than four ships | 4 in a row, the plus is a full card | The plus fills the empty place |
| Row of pilots | 64 high, face and ship 40 | 64 high, face 40, ship as text |
| Columns | tick 20, pilot, ship 230, last flew 150, fleets 150, chance 170 | tick, pilot, chance |
| At 1280 | ship 180, last flew 110, fleets 120, chance 160, or long names are cut | |
| Pop-ups | 704 wide, the explanation 512 | Drawer from the bottom |
| Bottom bar | 72 high, only with picks | Always |

## What it builds on

- `FleetInvites`, `FleetSeatCard`, `FleetSeatPilots`, `FleetSeatBar` and `FleetInvitedPilots` in `frontend/app/src/components/blocks/`.
- `line_owners` in `backend/fleets/helpers/ship_targets.py`, and `HullUse` in `backend/idle_assets/`.
- The bottom bar and pop-ups from [page-layouts](../page-layouts/README.md) and [phone-drawers](../phone-drawers/README.md).
- The toast from #4198, and search and filters from #4196: search on the left, 44 high. The screens were drawn before both were approved.
