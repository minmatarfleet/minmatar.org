# Navy and Open doctrine variants: what changes, and what it builds on

Status: approved, not built yet ([#4255](https://github.com/minmatarfleet/minmatar.org/issues/4255)). The screens are the images in
this folder: the site's own code with made-up pilots, faces, fleets and places.

Any doctrine can have a Navy variant. Typhoons in a battlefield bring Augorors, and on open grid they bring Guardians. It is an add-on:
a doctrine without one looks and works as it does today.

## What changed while designing it

| First boards | Approved | Why |
| --- | --- | --- |
| A mark on each ship for where it may go, then ships worked out from their hulls | Each variant has its own list of ships, set on Edit doctrine | Whoever runs the doctrine chooses the ships. Hulls only give the starting list |
| One setting on the doctrine, and a switch on the fleet | A toggle on the doctrine's own page that swaps the ships | The doctrine is what changes, so that is where pilots see it |
| One default for each doctrine | One default for each staging | Amamake fights in Navy complexes, other stagings don't |
| Every doctrine had a default to set | "Navy variant", off until someone turns it on | Most doctrines have only one set of ships |

## The rules

- **Each variant has its own ships**, with their roles and headings. Adding, moving or removing a ship changes only the variant that is
  shown. A ship can be in both.
- **Turning it on** gives a starting point: Open keeps the doctrine's ships, and Navy starts as a copy without the hulls a Navy gate
  refuses (Tech 2, Tech 3, pirate and capital ships). From there people add and remove ships: for Typhoons, Augorors out of Open.
- **"Add a fitting"** leaves those hulls out while Navy is shown, since they can't get in.
- **Turning it off** keeps the Open ships as the doctrine's ships. The review step lists what goes.
- **No Navy variant:** all the doctrine's ships, and the word "variant" appears nowhere: page, Schedule fleet, "What to bring", top card,
  ping, in-game message.
- The doctrine page opens on the default of our home staging, and the address keeps the toggle.
- Schedule fleet starts on the default of the fleet's location. Once the FC has chosen, changing the location leaves the choice alone.
- The fleet keeps its own variant. Changing a doctrine's default doesn't change a scheduled fleet.
- Switching a fleet says who has to pick again before it is saved. Those pilots see "Pick another ship" and "This fleet switched to
  Open." A ship that is in both variants stays picked.

## The words

| Where | Navy | Open |
| --- | --- | --- |
| Toggles | Navy | Open |
| Under the fleet's variant in the top card | Tech 1 and navy only | Tech 2 logi |
| Ping and in-game message | Variant: Navy, Tech 1 and navy only | Variant: Open, Tech 2 logi |

## Style

| Element | Where it sits |
| --- | --- |
| Toggle on the doctrine | The site's segmented control under the description, on the left edge, above the first role |
| "Navy variant" | `Switch` on Edit doctrine, between Category and Retired |
| Defaults | One row for each staging under the switch, only while it is on, with the toggle at the right edge |
| Ships of each variant | The same toggle under "Ships" on Edit doctrine, on the left edge. The count beside the heading is of the variant shown |
| Variant on Schedule fleet | Its own row under Doctrine, only when the doctrine has one |
| Variant on the fleet | A fact in the top card between Where and Fleet Commander, in the same lettering |

On a phone the toggle is in the same places, and the fleet's top card puts Variant beside Where.

## What it builds on

- `EveDoctrine.locations` (`backend/fittings/models.py`) already holds each doctrine's stagings. The default belongs on that link.
- `EveDoctrineFitting` holds each ship with its role, heading and capital order, so the variant belongs there. The screens work the ships out
  from their names, which is only how the drawing was made.
- Doctrines are versioned and changed by request, so the switch and the defaults belong in both (`backend/fittings/revisions.py`,
  `backend/fittings/helpers/doctrine_changes.py`), and on `frontend/app/src/pages/ships/doctrines/propose.astro`, which isn't drawn.
- The roles come from `backend/fittings/helpers/fleet_roles.py`.
- The fleet: `backend/fleets/models.py`, `backend/fleets/helpers/schedule_fleet.py`, `backend/fleets/helpers/composition.py`, and
  `backend/fleets/helpers/copy_fleet.py`, so a copied fleet keeps its variant.
- What pilots are told: `SECTION_DOCTRINE` in `backend/fleets/motd.py`, and `get_fleet_discord_notification` in
  `backend/fleets/notifications.py`, which doesn't name the doctrine today.
