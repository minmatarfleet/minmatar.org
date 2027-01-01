# Fleet ships, refits and in-game fittings

Upcoming fleets carry a ship list (the doctrine's fits plus any fleet-specific
catalog picks or pasted EFT), pilot volunteers per ship, FC-configured refits
and a private cyno system assignment per cyno volunteer.

## Signing up on the fleet page

The page has no Ships tab. **Overview** says what to bring (Pick your role: a card per doctrine role, its ships
under it) and **Participants** who is coming; each fact is in one of them. `src/helpers/fleet_coming.ts` works both
out, and `partials/fleet_ship_volunteers_component` saves every change and swaps in every piece that shows it.

**I'm coming** (`POST /api/fleets/{id}/coming`, `fleets/helpers/coming.py`) signs up without a question:

1. The pilot's last fleet on this doctrine within `HISTORY_DAYS`, else their last fleet of any kind: every character
   that flew there in a hull this fleet asks for, in that hull. The ship before a pod counts, not the capsule. When
   the list has two fits of the hull, the one they picked last time.
2. No such fleet: their main, in the doctrine's main ship they can fly (an Academy pilot, an Academy ship), else a ship the FC added. Never a
   capital or an alt's ship.
3. No ships on the fleet yet: only that they're coming (`EveFleetComing`). When the FC sets a doctrine or adds a fit,
   `fleets.tasks.notify_ships_picked` sends one Discord DM (`fleets.ships_picked`) to whoever still has no ship, and the page asks them to pick one.

A second press changes nothing. **I can't make it** (`DELETE`) removes every ship and answers an invite with Sitting
out. The FC of the fleet has no I'm coming: they're there anyway, and can still press Fly this on a ship.

The fleet's Discord pre-ping and start ping have an **I'm coming** button too (`fleets/notifications.py`; the bot's side
is `bot/app/fleet_coming/`). It calls `POST /api/fleets/{id}/discord-coming`, which signs the pilot who pressed it up the
same way and returns the private reply: their ships and a link to change them, or what to do when their Discord isn't
linked, they have no character, or they can't see the fleet. A private fleet's thread and a campaign coordinator's server
get the ping without the button.

Both pings also say what to capture, and that fleet comms may be recorded: [fleets/share-the-fight.md](fleets/share-the-fight.md).

"3 of 5" comes from the fleet's seats (`EveFleetShipTarget`): the FC sets a count per ship in **What to bring**, or a
seat over several hulls on the Invites tab. A role counts only the ships asked for; with none asked it counts everyone.

## Navy or Open

A fleet whose doctrine has a Navy variant ([fittings.md](fittings.md#navy-and-open)) flies one of its two ship lists. The
fleet form starts on the default of the form-up location until the FC picks; after that, moving the fleet leaves it alone.
The top card, the start ping and the MOTD name it, and only that variant's ships, plus any the FC added, can be picked.

The FC switches it in What to bring, which says first how many pilots that affects. A pilot whose ship the variant leaves
out stays signed up: their `ship-volunteers` row has `pick_again`, and the fleet page asks for another ship.

## In-game fittings (ESI)

Refits and custom (pasted EFT) fits are saved as fittings under the fleet
commander's character through ESI so the MOTD can link them. This needs the
`esi-fittings.write_fittings.v1` scope, exposed as the `FleetCommander`
token type (`eveonline/scopes.py`). The UI prompts the FC to add it when a
character lacks it; the API rejects the create with a 400 until then.

The same token type carries `esi-characters.read_contacts.v1` and
`esi-characters.write_contacts.v1`, so an FC can read and set their own
contacts to give temporary standings for a fleet. They were added in December
2026 and are listed in `NOT_GATED_SCOPES`, so a Fleet Commander token from
before still counts as one; the "Update ESI" task asks those FCs to log in
again.

**Deployment:** the EVE SSO application must be registered for
`esi-fittings.write_fittings.v1`, `esi-characters.read_contacts.v1` and
`esi-characters.write_contacts.v1`, otherwise the "Add Fleet Commander access"
login fails with `invalid_scope`.

Saved fittings are named `MM#<fleet id> <label>` and are deleted when the
fleet completes, is cancelled, auto-closes after losing its boss, is deleted,
or when the FC removes the refit or fit. A failed delete is logged and retried
on the next close (`fleets/helpers/esi_fittings.py`).

## Cancelled fleets

When a fleet's status changes to cancelled (the FC's Cancel button, or an
allied fleet whose FC can no longer host it), every pilot who signed up
for it gets one Discord DM saying so, except the FC. The `fleets.cancelled`
notification sends it from a worker after the save commits, paced, and at most
once per pilot per fleet (`fleets/helpers/cancel_notice.py`). A fleet that never
ran and is removed (deleted, not cancelled) sends nothing. Nothing else is sent
before a fleet: the alliance doesn't allow pre-pings. The one exception is
`fleets.ships_picked` above, which a pilot asks for by signing up before there
are ships.

## MOTD

`fleets/motd.py` renders fits and refits as in-game `fitting:` DNA links
(`fleets/helpers/eft_items.py`). ESI caps the MOTD at 4000 characters; when a
fleet overflows, the refit section is dropped first, then fit links fall back
to web links.

## Roles from ships

Fleet roles fill themselves from the ship a pilot volunteers or is flying in
fleet (`backend/fleets/helpers/fit_roles.py`, read off the fit's EFT):

- **Links**: online command bursts; the pilot picks which kinds they run.
- **Logi**: two or more remote reps or cap transfers, or one on a logi hull.
- **Cynos**: any cynosural field generator.
- **Interdiction**: an Interdiction Sphere Launcher, Warp Disruption Field
  Generator or Micro Jump Field Generator.
- **ECM**: any ECM jammer or ECM burst.
- **Neuts**: two or more energy neutralizers.

`GET /api/fleets/{id}/roles` (`backend/fleets/helpers/role_coverage.py`)
lists who fills each. Logi FC is the one role still signed up for. The
website counts "X of Y roles filled" from rows with a target: Logi FC, each
link kind, cynos (2), and on strategic fleets interdiction (2), neuts (2)
and ECM (1). The backend sends those last three as `wanted`
(`INTERDICTION_WANTED`, `NEUTS_WANTED`, `ECM_WANTED`), 0 on other fleets,
where the rows list who brings them without a target. A row shows only when
a composition fit fills the role or a pilot already brings it. The desktop
fleet window still lists only logi, links and cyno.

## Cyno systems

The system an FC assigns to a cyno volunteer is never written to the MOTD or
returned to other pilots; it is sent to the volunteer by Discord DM
(`fleets/helpers/cyno_notifications.py`).
