# Fittings and doctrines

How the site keeps the fittings and doctrines pilots fly. The fitting engine and fit check are in
[capabilities/capability-engine-design.md](capabilities/capability-engine-design.md).

## Roles on a doctrine

A fitting has two roles in a doctrine:

- Its **placement** (`EveDoctrineFitting.role`: primary, academy, support, utility, alts, capitals) says who brings it.
  The website calls the primary list **Core**; "Primary" is a capital's place (below).
- Its **fleet role** says what it does, as one of the [Fleet Roles guides](fleets/fleet-role-training-plan.md). Capitals
  and Alts have none. The API gives it as `doctrine_role` on each fitting of a doctrine and each ship of a fleet's
  composition. The doctrine page, a fleet's ships and the ship picker group by it.

`backend/fittings/helpers/fleet_roles.py` works the fleet role out from the fitted modules, so a new fit needs no setup.
The first rule that matches wins:

| Fitted | Fleet role |
| --- | --- |
| 2 or more command bursts | Fleet Support |
| An interdiction sphere launcher or a micro jump field generator | Fleet Disruption |
| A warp disruption field generator | Fleet Support |
| 3 or more ECM modules | Electronic Warfare |
| 2 or more remote repairers or capacitor transmitters, or 1 mutadaptive repairer | Remote Repair |
| 3 or more energy neutralizers | Capacitor Warfare |
| 5 or more smartbombs, unless it is a primary ship | Fleet Disruption |
| None of these, in primary or academy | Damage |
| None of these, elsewhere | Fleet Support |

When the modules don't tell the whole story, a doctrine change request can set the role (`fleet_roles`, by fitting id;
left out, the roles stay as they are). `EveDoctrineFitting.fleet_role` keeps it, and blank means automatic. It is reviewed
and recorded like any other doctrine change.

A primary ship whose role is Damage is a **main ship** (`main_ship` in the API): what every pilot who can should bring.

Capitals can have a **capital order**: in each class (dreads, carriers, FAX) one ship can be Primary,
the one to bring first, and others Secondary. The API says the class as `capital_class`.
`EveDoctrineFitting.capital_order` keeps the order, blank means none, and the API gives it as `capital_order`. A doctrine
change request sets it (`capital_order`, by fitting id; left out, the order stays as it is). A fitting moved out
of the capitals loses its place.

`academy` in `GET /api/learning/skill-plans/doctrines/{id}` says whether the viewer flies with the academy.

The doctrine page looks the same to everyone; the Academy's ships are grey for pilots outside it, and only the ships a pilot
is ready for are marked. A fleet's ships are faded when they aren't the viewer's to bring: the Academy's fits for members,
and for academy pilots the ships none of their characters can fly yet. A ship nobody has been rated for stays open
(`viewer_fit` in the fleet's composition, from `backend/fleets/helpers/viewer_fit.py`).

## Navy and Open

The same doctrine needs different ships behind a navy gate than on open grid. A doctrine can have a **Navy variant**
(`EveDoctrine.navy_variant`, off until an editor turns it on). Design: [#4255](https://github.com/minmatarfleet/minmatar.org/issues/4255).
Without one nothing on the site says Navy or Open.

- **Each variant has its own ships**, with their own placement and fleet role. The doctrine's `composition` is its Open
  list; `navy_composition` and `navy_fleet_roles` are the Navy one. A ship both have in the same way is one
  `EveDoctrineFitting` row with a blank `variant`; otherwise the row names its variant, so a fit can have two rows.
  Code that wants one list asks `placements_of(doctrine, variant)`; code that wants every ship of a doctrine (market,
  skills, readiness) reads all rows and must not count a fit twice.
- **Turning it on**: Open keeps the doctrine's ships. Navy starts as a copy without the hulls a navy gate refuses
  (`hulls_through_navy_gate`: tech 2, tech 3, pirate, capital), unless the change names its Navy ships. Editors change both
  from there. A change that doesn't name them leaves the Navy ships alone. **Turning it off** keeps the Open ships.
- **On Edit doctrine** a Navy / Open toggle under "Ships" picks the list being edited, and "Add a fitting" leaves out the
  hulls a navy gate refuses while Navy is shown (`navy_gate` on `GET /api/fittings`). Turning the variant on adds
  each Navy ship to the review, and turning it off lists each one that goes. Propose a doctrine has the same toggle; its
  Navy ships start from the Open ones picked when it is first opened.
- **Defaults**: `default_variants` holds the editor's choice by location id. A staging without one, or no staging, is
  Open. The doctrine page opens on the home staging's default, and `?variant=` keeps what the pilot picked.
- **A fleet keeps its own** (`EveFleet.doctrine_variant`), so a new default never changes a scheduled fleet. A fleet from
  before the doctrine had variants stays blank and flies the Open ships. See
  [fleet-ships-and-refits.md](fleet-ships-and-refits.md#navy-or-open).
- The switch, the defaults and both lists are part of change requests, the change history and restoring.

The rules are in `fittings/helpers/doctrine_variants.py` and `fittings/helpers/doctrine_changes.py`; the site's side is
`frontend/app/src/helpers/doctrine_variants.ts`.

## Where a doctrine is flown, and who is ready

`GET /api/doctrines/board` groups the doctrines by place for the list and the row at the foot of a doctrine's page:
deployments first, then the home staging (`backend/fittings/helpers/doctrine_places.py`). A doctrine flown from several is in
each, and one with no location, or only ones the viewer doesn't get a place for, is under the home staging. The list
(`/ships/doctrines/`) has a tab for each place, kept in the address as `?tab=`, and no tabs when there is one place. The row
shows each doctrine once, under its first place.
A deployment the viewer may not know about has no name; the rules are those of `GET /api/structures/locations/stagings`
(`backend/structures/stagings.py`). Signed in, it also says whether the pilot is ready.
The doctrines themselves (`GET /api/doctrines` and `/api/doctrines/{id}`) follow the same rules: `location_ids` leaves out
every location the viewer may not know about.

`GET /api/doctrines/{id}/readiness` has the detail for the signed-in pilot: which ships are ready, and the one thing to
fix first. The rules are in `backend/fittings/helpers/doctrine_readiness.py`:

- **Ready** is one ship of the doctrine that one of their characters can fly (`doctrine_ready` in the
  [capability engine](capabilities/capability-engine-design.md)) and that any of them has at one of the doctrine's locations. The Academy's
  ships count only for its pilots; capitals and alts don't count.
- **Not ready** gives the first of these that is true: a ship they can fly is somewhere else, they have no such ship, or
  their skills are short.
- **Unknown** (no state on the page) is when the site hasn't read the main character's assets and skills in the last
  seven days, or hasn't rated the pilot for any ship that counts. An alt not read in seven days is left out.

## Where a fit is listed

A fit's tags say what a pilot does with it and how it is flown; nothing else places it. The vocabulary is `FittingTag`
(`backend/fittings/models.py`), and tags are set on the fitting's edit page, in the Django admin or through the
MCP. An edit to the tags alone applies at once, on the edit page and with the MCP's `set_fitting_tags`, with no change request (BearThatCares, December 2026: "Updating
categories shouldn't require a approval flow"), for whoever may propose or review fits; it is in the fit's history like
any other edit. A change request waiting on the fit gets the new tags too, so approving it doesn't bring the old ones back.

- **Areas** (`FITTING_AREAS`): Solo, Small gang, Fleets (the Fleet Composition tag), Capitals, Faction warfare, Industry,
  Exploration and PVE. A fit can be in several. A structure's fit needs no tag: its hull says so.
- **Style** (`FITTING_STYLES`): Brawl, Kite, Tackle, Remote repair and so on. A fit shows one, the first it has.
- Highsec, Nullsec, Nanogang and New Player Friendly are neither.

`GET /api/fittings` gives them as `areas` and `style`. Every tag can also be a market category of a location
(`market_categories`), which decides what its sell orders cover, so tagging fits can change that.

The list (`/ships/fittings/`, `FittingBrowser`, rules in `frontend/app/src/helpers/fitting_browse.ts`) shows one area at
a time. The first four areas are tabs; the others are in More, and show as a tab while open. The whole card opens the fit. It opens on Solo, then on the last area picked, kept in the `fittings_area` cookie. New player
friendly fits come first, then tech 1 hulls, then the rest. An area with 13 fits or more also asks for a ship size. A
search looks in every area, by name, hull, ship class and tags, and its field is as wide as a card. Each card (`FittingBrowseCard`) is the ship's art with
the style and name over it: four in a row, three on tablets and two on phones, where new player friendly fits share one outline ([design](design/visual-character/README.md)). A fit no area holds is under Other, which is gone once
every fit has one. Old links with `?tag=` or `?ship_type=` open that area, or search for it.

**Download** (`FittingDownload`, the icon after share on the title) gives the fits shown, or every fit, as one file in EVE's fitting XML, for pyfa and the EVE
client: `GET /api/fittings/xml`, open to everyone like the list (`backend/fittings/helpers/fitting_xml.py`). Each refit is
its own entry and structures are left out. The format has no loaded charges, so a full load goes in the cargo. An item the
site doesn't know is left out, and the fit's description names it. The file is a snapshot: importing it again adds the fits
again rather than updating them.

## What an opened fit answers

| Question | Endpoint | Who | Code |
| --- | --- | --- | --- |
| Does it fit me? | `GET /api/fittings/{id}/check` | Everyone. Signed out, or with no skills read yet, every skill is at V | `backend/fittings/helpers/pilot_fit.py`, rules in `backend/capabilities/engine/pilot_fit.py` |
| Can I buy it? | `GET /api/fittings/{id}/supply` | Everyone, but a deployment only shows to those who may know about it (`backend/structures/stagings.py`), and contracts only to pilots with `market.contracts.view` | `backend/fittings/helpers/fitting_supply.py` |
| Who flies it? | `GET /api/fittings/{id}/pilots` | Alliance pilots | `backend/fittings/helpers/hull_pilots.py` |
| What changed? | `GET /api/fittings/{id}/changes` | Everyone | `backend/fittings/helpers/fitting_history.py`, see "The History tab" |

The `FittingView` and the fitting page show the same `FittingDetails` ([design](design/fitting-viewer/README.md)); a
part that fails says so, or is left out, and the fit still opens. The ring is on one side, and four tabs on the other,
always there: Overview, Skill plan, Purchase and History. A click on a ship of a doctrine, a fleet, Fleet Roles or
Market seeding opens the viewer; its Copy fit is the one way to copy (a ship added to a fleet by hand, without a fit,
keeps Copy in its pop-up). When the fit is over for the pilot, one red line under the ring says by how much and leads to
the swaps. "Copy fit" is always there and red when the fit works; "Copy with swaps" joins it, red, when only the swaps
do. Picking another character on the Skill plan tab asks `fitting_check_component` again, which sends the ring, the red
line, the Copy buttons and that character's skill plan. The old 3D page (`/ships/fittings/render/{id}`) redirects to the
fitting page.

- **The ring** (`FittingRing`, positions in `frontend/app/src/helpers/fitting_ring.ts`) has high slots at the top, mid on
  the right, low at the bottom, rigs on the left, and subsystems or services with them. Each slot is a piece cut
  from the ring with its icon tilted to match, every rack is centred on its side and reads left to right or top to bottom, and
  the pieces get narrower until all fit. Each module names the CPU and power grid it takes with the pilot's skills
  (`modules` of the check). Under the ring is only the red line, when
  the fit is over. Drones, cargo and the fit text aren't shown: Copy fit brings them.
- **Overview** has the description, five pilots who fly the hull, and closed rows for pods and refits when the fit has them, each
  with its own Copy.
- **The ship in the middle** is a cut-out in `frontend/app/public/images/ships/cutouts/`, one per hull, made once from the
  image server's renders. After CCP adds a hull, run `frontend/app/scripts/cutout_ships.py` with its type ID (its header says how) and
  commit the picture and `src/data/ship_cutouts.json`. A hull without one shows its ordinary render, faded.
  On large screens a 3D model takes its place, turns slowly and can be dragged (`FittingShipModel`). The models come from EstamelGG's
  EVE Model Gallery and are up to 20 MB, so only those of 5 MB or less are used: `src/data/ship_models.json`, made by
  `frontend/app/scripts/ship_models.mjs`. Run that too after CCP adds a hull. Phones, slower computers, reduced motion, data saving and
  every other hull keep the picture. The 3D viewer's script loads only with a model.
- **Behind the page and the pop-up** is the red nebula (`fitting-cover.jpg`), darker on the left, under the words. On the page it fills
  the whole screen.
- **Purchase** has a row for the home staging, then the deployment, with how many are on contract and on market, and "from" the
  lowest price. Nothing there is a grey 0; a place whose market we don't read says "Not tracked". The server leaves out what a
  pilot may not see (`contracts` is null, the deployment has no row), so the page never holds it.
  - On market counts the ships the sell orders there could build: hull, modules and drones, not cargo or ammo. "From" is the cost
    of one ship's parts at the cheapest orders.
  - On contract leaves out contracts that ended, are priced at 0, or ask more than three times the fit's Jita value
    (`FAR_TOO_EXPENSIVE`; on 2027-01-02 real ones asked up to 1.7 times, the absurd ones 4 to 120 times). Without a Jita price for
    the hull and every module, no contract is called too expensive.
- **It fits** when the character can use the hull and every module, and CPU, power grid and calibration are enough. Ammo
  and drones they can't use yet don't count: those are the skill plan's.
- **Swaps** are the fewest modules to change so it fits now, three kinds at most. A module may become what is recorded
  for it on the fit (module swaps), or else its Compact version. A module the character can't use has to change.
- **Who flies it** counts the hull, not the exact fit: the five with the most kills in it over 90 days.

## Restocking deployed ships

The asset sync reads what is inside every ship. For assembled doctrine hulls at a deployment (a location with `deployment_active`, listed on the doctrine) it is kept in `DeployedShip` (`backend/fittings/helpers/deployed_ships.py`), at no extra ESI call. `backend/fittings/helpers/restock.py` compares each ship with the closest doctrine fit for its hull, and the `restock_ships` rule makes one suggestion per pilot and deployment on `/tasks/` ([Tasks](tasks/README.md)). It never messages anyone.

- **Counted as the same:** a sibling (another meta level or faction; ammo, drones and rigs must also be the same kind), and a fitted module that sits in the hold, as after a refit.
- **Missing module:** only when a slot of its kind is empty (`DeployedShip.slots`, from the ESI slot flags). A slot holding another module is the pilot's choice, and when more modules are missing than slots are empty, none is named.
- **Running low:** paste, ammo and fighters at a quarter or less of what the fit carries. Drones count together, whatever the mix, and so does ammo of one weapon and size: a ship full of Hail S isn't asked for EMP S. Paste, cap boosters, probes and command burst charges count one by one.
- **Not asked for:** boosters, and the spare modules, scripts and mobile depots the fit carries for refits.
- **Left alone:** packaged ships, ships holding less than 70% of a doctrine fit's modules (somebody's own fit), assets not read for 7 days, and deployments the pilot may not be told about.
- A hull with several fits is compared with the one it shares most modules with, then most exact modules, then least missing.
- After "Not now", or 30 days, the pilot isn't asked again until the place has a new campaign.
- The list is as old as the last asset sync, normally up to 4 hours. A ship out in space isn't in a hangar, so it is off the list until it docks.
- The opened task shows what to buy, to copy for multibuy, then which ship gets what (`TaskRestockList.astro`). It is worked out when opened (`restock` on `GET /api/tasks/{task_id}`), so it can be newer than the row. Design: [Restock task](design/restock-task/README.md).

## Change history

Every change to a fitting or doctrine is kept as a `ChangeRevision` (`backend/fittings/models.py`): the whole state
after the change, which fields changed, when, who made it, who proposed it, how, and why. Proposers and fitting admins
read it under "Change history" on the fitting and doctrine edit pages, and in the Django admin (read only).

### What is recorded

| Object | In each version |
| --- | --- |
| Fitting | name, ship, EFT, description, aliases, catalog key, fleet role guide, pods, fleet job, tags, refits, module swaps, skill corrections, and whether it is active, retired or deleted |
| Doctrine | name, type, description, which fittings hold which role, the fleet roles reviewers chose, the capital order, staging locations, and its status |

Left out on purpose: a refit's "needs review" flag, who added a skill correction, and a pod's priority, description
and escape frigates (they are the pod's own). A staging location being retired isn't a change to its doctrines. A test
fails when a fitting, a doctrine or one of their related rows gains a column that is neither recorded nor left out, or
when a related model isn't watched. When a
snapshot starts recording a new field, add it at the top level: the next check adds it to each history as a version of
its own, which isn't counted as a change.

### How a change gets in

`backend/fittings/revisions.py` has three layers, so a change is recorded whichever way it is made:

1. **Site actions** run inside `changing(user, source, change_request=, note=)` (or `@changes_directly`). One action is
   one version, with the person and the reason. An approved request names its reviewer, its proposer and its note.
2. **Any other code** that saves, deletes or changes tags, pods and placements is seen by
   `backend/fittings/revision_signals.py` and recorded at once, as changed by the site.
3. **What Django can't see** (raw SQL, `QuerySet.update`, a data migration) is recorded as "Changed outside the site"
   before the next change to that object, or by the hourly check. The exception is a migration that adds a field and
   fills it in: the values join the history with the new field, not as a change.

The version is written in the same transaction as the change. If it can't be recorded, the change isn't made.

### Why it can be trusted

- Versions are only ever added. The model, its queryset and the admin refuse edits and deletes.
- Versions have no foreign keys, so deleting a fitting, a doctrine or a user keeps the history.
- Each version carries a hash of its content and of the version before it, so editing or removing one in the database
  breaks the chain. `ChangeHead` keeps the end of each chain in a table of its own, so removing the newest versions, or
  all of them, shows too. Later versions go on from the head, so the gap stays visible.
- `fittings.tasks.check_change_history` runs every hour, with a Sentry cron monitor in case it stops. It recomputes
  every chain, logs an error (Sentry) for a version that was altered or removed, and records changes the site didn't
  see with a warning. It also logs the number of chains and one digest of all their ends to the worker's log, outside
  the database.

Someone with write access to the database who knows this design could still rewrite a chain and its head together. Only
the logged digests and the database backups would show that.

### The older history

`EveFittingHistory` and `EveDoctrineHistory` stored a state only when an edit replaced it, without who or why. They are
still written and never deleted. The first time an object is read or checked, its rows become its first versions
("From the older history"), with the reviewer where an approved request matches the time. They hold only the fields
the older history followed. The next version, "Version when this history began", holds everything as it was that day and
names nobody, because who changed the other fields, or when, isn't known.

### Where a doctrine is flown from

An assistant proposes a doctrine's staging locations with its other changes; the website's editor doesn't have them yet, so
the other way is the Django admin. A request's diff lists the locations added and removed, and one its reader may not
know about (`backend/structures/stagings.py`) shows as "A hidden or retired location".

### Restoring

Restoring applies the old values as a new version, so nothing is overwritten. Fitting admins restore directly; other
proposers file a change request. A fitting gets its name, EFT, ship, description, aliases, pods, fleet job and tags
back; a doctrine its name, type, description, fittings, chosen fleet roles and capital order. Refits, module swaps and skill
corrections are edited on their own. The page shows what a restore would change before the button.

### API

`GET /api/fittings/{id}/changes` is what everyone sees, signed out too: the History tab of a fit
(`fittings/helpers/fitting_history.py`, `FittingHistory.astro`). See "The History tab" below. The rest is for proposers and
fitting admins.

`GET /api/fittings/{id}/history` and `GET /api/doctrines/{id}/history` return 50 versions, newest first;
`?before=<number>` gives older ones. `POST .../history/{id}/restore` restores one.

### The History tab

The last tab of an opened fit, always there. A fit that never changed says "No changes yet". A row leads with the picture of
the first module or cargo item that changed, or the ship when neither did.
BearThatCares, 2026-12-27: "Anyone can see fit history, it's not really opsec."

- A row is one person's changes in a row on one EVE day, from its start to its end. A day that ends as it began has no row.
- Shown: the name, the description, modules, drones, cargo and refits. Changes to anything else (tags, aliases, pods, module
  swaps, the catalog fields) have no row, and nor has a fit text whose lines only moved.
- Modules pair inside a slot, first with one of the same EVE group. Another charge loaded in a module that stayed is listed
  with the cargo.
- Who is the proposer, else whoever made the change, by main character. A username is never shown: somebody without a main
  character, and a change nobody was recorded for, has no name. The approver isn't told. For the older history the Django
  admin's log names the person when it has an entry within ten seconds.
- The older history began on Apr 5, 2026 (`HISTORY_BEGAN`); a fit made before that says so under the list.
- Reading it writes nothing. Changes the site didn't see show after the hourly check.
