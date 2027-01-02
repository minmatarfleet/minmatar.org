# Feature catalog

Reference for every feature in `backend/groups/features/registry.py`. The registry is the source of truth. `groups/tests/test_feature_catalog_doc.py` fails when a registry code is missing here or its scope, legacy permission or `on_leave` note disagrees, so add the row in the same PR as the code. Default wiring is seeded only when a feature's M2M sets are empty; live wiring may differ (check Django admin → Pilot features).

Unless noted, features deny community statuses `on_leave` and `alumni` on the scope path. The optional `legacy_permission` column is the Django permission used as a fallback by `can_use_feature`.

## Tribes

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `tribes.apply` | `tribe_group_target` | `tribes.add_tribegroupmembership` | Alliance, Associate (overridable per `TribeGroup.allowed_affiliations`) |
| `tribes.manage_memberships` | `tribe_chief` | `tribes.change_tribegroupmembership` | — (chiefs) |

## Fleets

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `fleets.view` | `resource_match` | `fleets.view_evefleet` | Alliance, Militia, Associate |
| `fleets.view_alliance` | `affiliation` | — | Alliance (no `on_leave` deny, and alumni keep it too). Militia and Associate pilots see only their groups' fleets, forwarded fleets and their campaigns' fleets |
| `fleets.create` | `affiliation` | `fleets.add_evefleet` | Alliance |
| `fleets.delete` | `staff` | `fleets.delete_evefleet` | staff permission |
| `fleets.mail` | `affiliation` | — | Alliance (only the fleet's creator, its group's managers or a superuser may send; asks for the executor scope on the sending character; see `docs/fleets/fc-mail.md`) |

## SRP

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `srp.view` | `affiliation` | `srp.view_evefleetshipreimbursement` | Alliance, Militia |
| `srp.submit` | `resource_match` | — | Alliance |
| `battlereports.manage` | `staff` | — | staff permission `battlereports.change_battlereport` (any battle report, not only your own) |
| `srp.resolve` | `staff` | `srp.add_evefleetshipreimbursement` | staff permission |
| `srp.process` | `staff` | `srp.change_evefleetshipreimbursement` | staff permission |
| `srp.fleet_deny` | `affiliation` | — | Alliance (an FC sees SRP on fleets they **created** and may only reject pending requests, with a reason; the fleet check is in `srp/endpoints/requests/helpers.py`) |
| `srp.programs.manage` | `staff` | `srp.change_shipreimbursementprogram` | staff permission (edit SRP amounts, recalculate outstanding) |

## Structures and moons

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `structures.view` | `affiliation` | `structures.view_evestructure` | Alliance, Associate |
| `jumps.ask_cynos` | `tribe_membership` | — | Dreads (`capitals.dreads`), Faxes (`capitals.faxes`) and Fleet Commanders (`pulse.fleet-commanders`): ask pilots for cynos from the jump planner |
| `structures.locations.manage` | `tribe_chief` | `eveonline.change_evelocation` | Freighters tribe group (`supply.freighters`). Every timezone chief of the group and that tribe's chief approve, edit and retire structures, and see restricted ones. They also approve the taxes pilots suggest, including a system's faction warfare discount; the planner, order pricing and buyback refining cost with them. Switching Market or Price tracking, or retiring a structure with either on, also needs `market.manage`. Seeing or changing a deployment's campaign, including its name in the structure's history, also needs `eveonline.change_evelocation` or `campaigns.manage`. |
| `structures.timers.view` | `affiliation` | `structures.view_evestructuretimer` | Alliance, Associate |
| `structures.timers.manage` | `affiliation` | `structures.add_evestructuretimer` | Alliance |
| `structures.timers.correct` | `tribe_membership` | `structures.change_evestructuretimer` | Fleet Commanders (`pulse.fleet-commanders`) |
| `moons.view` | `affiliation` | `moons.view_evemoon` | Alliance |
| `moons.manage` | `staff` | `moons.add_evemoon` | staff permission |

## Services and content

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `posts.create` | `affiliation` | `posts.add_evepost` | Alliance |
| `posts.edit` | `affiliation` | `posts.change_evepost` | Alliance (author check in endpoint) |
| `posts.delete` | `affiliation` | `posts.delete_evepost` | Alliance (author check in endpoint) |
| `creators.connect` | `tribe_membership` | — | Thinkspeak (`pulse.thinkspeak`) |
| `campaigns.content` | `tribe_membership` | — | Thinkspeak (`pulse.thinkspeak`) |
| `posts.tags.manage` | `tribe_membership` | `posts.change_evetag` | Thinkspeak (`pulse.thinkspeak`) |
| `reddit.approvals.manage` | `tribe_membership` | `reddit.change_redditpostchangerequest` | Thinkspeak (`pulse.thinkspeak`) |
| `fleets.npsi_sources.manage` | `tribe_membership` | `fleets.change_npsieventsource` | Fleet Commanders (`pulse.fleet-commanders`) |
| `help_tickets.manage` | `tribe_membership` | `help_tickets.change_helprequestcategory` | Technology (`pulse.technology`) |

## Industry

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `industry.order.submit` | `tribe_chief` | — | Supply tribe groups (`supply.production`, `supply.mining`, `supply.planetary-interaction`) |
| `industry.order.manage` | `tribe_chief` | `industry.change_industryorder` | Supply tribe groups (same as `industry.order.submit`); edit order deadline, location, contract recipient, campaign and fulfilled state; cancel any order with a reason; maintain delivery locations and catalog strategy |
| `industry.order.submit.produced` | `tribe_membership` | — | Supply Market tribe group (`supply.market`); orders limited to produced catalog items |
| `industry.loyalty.trade` | `affiliation` | — | Alliance, Militia, Associate (post LP sell orders on the buyback board) |
| `industry.loyalty.buy` | `affiliation` | — | Alliance, Associate (buy LP or blueprints on the site and pay straight away; everyone else's order opens a help ticket) |
| `industry.loyalty.manage` | `tribe_membership` | — | LP buyback tribe group (`supply.loyalty-points`): post buy orders, claim and settle, and answer and fill the orders of pilots buying LP |
| `industry.loyalty.settings` | `tribe_membership` | `industry.change_industryloyaltypoint` | LP buyback tribe group (`supply.loyalty-points`): what we buy and sell LP for, volume discounts, blueprint fee |
| `market.manage` | `tribe_membership` | `eveonline.change_evelocation` | Market tribe group (`supply.market`): hubs and stocking expectations |
| `market.contracts.view` | `affiliation` | — | Alliance, Associate (the Contracts tab on Market seeding, and the API behind it; no `on_leave` deny) |
| `market.fitting_buy_orders.create` | `affiliation` | — | Alliance, Associate (create a fitting buy order; everyone else gets 403 and no Create order button) |
| `buyback.manage` | `tribe_membership` | `buyback.change_evebuybacksettings` | Mining tribe group (`supply.mining`): buyback rates, location, accepted items |
| `freight.manage` | `tribe_chief` | `freight.change_evefreightroute` | Freighters tribe group (`supply.freighters`). Every timezone chief of the group and that tribe's chief manage freight standard routes, freeform pricing, add-ons (Express, the alliance logistics list), collateral and the PushX / Black Frog comparison prices, the supported systems, kickout station models, visibility, the service settings (freight corporation, new-route defaults, quote disclaimer), removing a route made in error and reading the change log. Only Fleet Commanders (`pulse.fleet-commanders`) can mark a haul Urgent; alliance logistics is for the CEOs of listed corporations. See `docs/freight/pricing.md`. |
| `freight.ships` | `characters` | — | characters that freight managers (`freight.manage`) add, while the tab is in testing ([freight/ships.md](../freight/ships.md)) |
| `idle_assets.view` | `auth_group` | — | none: superusers only until a group is wired, while the Assets pages are hidden ([idle-assets.md](../idle-assets.md)) |
| `idle_assets.export` | `auth_group` | — | none: superusers only until a group of freighter pilots is wired. Needs `idle_assets.view` too ([idle-assets.md](../idle-assets.md)) |
| `market.ship_orders` | `characters` | — | characters that superusers add, while the pages are in testing ([ship-orders.md](../ship-orders.md)) |
| `freight.contracts.view_all` | `tribe_membership` | — | Freighters tribe group (`supply.freighters`): see every open contract on `/market/freight/contracts/`, with rewards and collateral, and open a finished one in the history to its route, amounts, delivery time and quote check. The server leaves those fields out for everyone else. Everyone else sees only the contracts their own characters issued; visitors see none. `freight.manage` holders and superusers also see every contract. |

In Freight Routes, managers can enable **Shadow contracts** for one direction. The calculator and contract listings show those routes and contracts to signed-in Alliance members and site superusers. A shadow toggle applies to every route and existing contract with the same origin and destination. Retire a shadow route to stop new quotes and keep its contract history private. The public homepage excludes shadow contracts from its freight count and volume.

## Campaigns

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `campaigns.view` | `affiliation` | `campaigns.view_campaign` | Alliance, Militia, Associate |
| `campaigns.enlist` | `affiliation` | `campaigns.add_campaignenlistment` | Alliance |
| `campaigns.form_gang` | `affiliation` | `campaigns.add_campaignevent` | Alliance |
| `campaigns.create` | `auth_group` | `campaigns.add_campaign` | — (no groups seeded; the legacy permission decides) |
| `campaigns.manage` | `staff` | `campaigns.change_campaign` | staff permission |

## Fleet voice

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `voice.join` | `affiliation` | — | Alliance, Associate (Lobby, Open channels and their Mumble fleets; see [mumble-architecture.md](../mumble-architecture.md)) |
| `voice.commander` | `tribe_membership` | — | Fleet Commanders (`pulse.fleet-commanders`): Commanders in every Mumble fleet branch |
| `voice.admin` | `auth_group` | — | — (superusers; Strategic FCs are voice admins through `fleets.manage_any`) (no `on_leave` deny) |

## Intel

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `intel.view` | `affiliation` | `intel.view_intelreport` | Alliance, Associate |
| `intel.report` | `affiliation` | `intel.add_intelreport` | Alliance, Associate |
| `intel.affiliations` | `staff` | `intel.change_intelaffiliation` | staff permission |
| `intel.standings` | `affiliation` | | Alliance: [affiliations](../intel/affiliations.md) |
| `intel.standings.fleet_commanders` | `tribe_membership` | | Fleet Commanders (`pulse.fleet-commanders`): set standings, add and confirm; see what is saved for Fleet Commanders and Recon |
| `intel.standings.diplomats` | `tribe_membership` | | Diplomacy (`support.diplomacy`): the same, and see what is saved for Diplomats |
| `intel.standings.recon` | `tribe_membership` | | Recon (`intel.scouts`): add structures, stagings, ship caches and notes, answer recommendations; see what is saved for Fleet Commanders and Recon |
| `intel.tasks` | `tribe_membership` | | Recon (`intel.scouts`): scout for fleets ([scouting](../fleets/scouting.md)), record a structure's condition |
| `intel.tasks.manage` | `tribe_membership` | | Fleet Commanders (`pulse.fleet-commanders`): mark hitlist targets; `fleets.manage_any` holders (Strategic FCs) may too |
| `intel.capitals` | `tribe_membership` | | Fleet Commanders (`pulse.fleet-commanders`), Recon (`intel.scouts`) |

## Staff / administration

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `applications.view` | `staff` | `applications.view_evecorporationapplication` | staff permission |
| `recruitment.scout` | `staff` | `recruitment.add_scoutoutreach` | staff permission (register scout replies, read click stats) |
| `applications.manage` | `staff` | `applications.change_evecorporationapplication` | staff permission (all of Corporation applications, for every corporation. A corporation's CEO and directors also open Active, Records and Recruits there, for the corporations they lead; a single application's page follows the API, which also admits the corp's recruiters) |
| `characters.view_staff` | `staff` | `eveonline.view_evecharacter` | staff permission; a pilot's ships also need to be in a corporation the viewer is CEO or director of (superusers see all) |
| `characters.delete_staff` | `staff` | `eveonline.delete_evecharacter` | staff permission |
| `fittings.doctrine.approve` | `tribe_chief` | — | Readiness tribe group (`pulse.readiness`) chiefs; the tier approve permissions still grant it in the API |
| `fittings.doctrine.propose` | `tribe_membership` | — | Readiness tribe group (`pulse.readiness`); the tier change permissions still grant it in the API |
| `fittings.admin` | `staff` | `fittings.change_evefitting` | staff permission (superusers too): create, edit, retire and restore fittings and doctrines on the site without review |
| `tech.ops` | `auth_group` | — | Technology Team auth group (no `on_leave` deny) |
| `agent.mcp.use` | `affiliation` | — | Alliance, Associate (sign in to the agent MCP from Claude, ChatGPT or Gemini, plan industry jobs; [agent-pilot-sign-in.md](agent-pilot-sign-in.md)) |
| `agent.mcp.admin` | `auth_group` | — | none: superusers only, and `is_superuser` is also checked in code, so wiring never widens it; superusers pass every feature, so the admin kill switch is the real off switch (no `on_leave` deny) |
| `publishing.submit` | `auth_group` | — | group `Media Submitters`: wire the Thinkspeak Media submitter rank's group (`docs/media/README.md`) |
| `publishing.approve` | `staff` | `publishing.approve_submission` | staff permission; superusers and the `Media Editors` group, which a migration gives the permission (approve, schedule, send back, publish; no `on_leave` deny) |
| `publishing.setup` | `staff` | `publishing.manage_setup` | staff permission; superusers only (the publishing setup page: sign-ins, storage, Discord channels; no `on_leave` deny) |
| `alliance.health` | `staff` | `alliance.view_alliancehealth` | staff permission (no `on_leave` deny) |
| `alliance.health.executor` | `auth_group` | — | People Team auth group (every corporation on the health board, change any member's community status, except promoting from trial) |
| `tribes.structure.manage` | `auth_group` | `tribes.change_tribe` | People Team auth group (create, rename and archive tribes and groups, change any chief; see [tribes/tribe-structure.md](../tribes/tribe-structure.md)) |
| `tribes.configure` | `staff` | `tribes.change_tribegroup` | staff permission; superusers (a group's join rules and switches, locks, a tribe's description and Discord channel, the configuration log; *granting* pilot features to a group is superusers only; see [tribes/group-settings.md](../tribes/group-settings.md#superuser-configuration)) |
| `corporations.affiliation.manage` | `auth_group` | `groups.change_affiliationtype` | People Team auth group (put a corporation on an affiliation type or take it off, with history; see [authorization.md](authorization.md#setting-a-corporations-affiliation)) |
| `surveys.manage` | `staff` | `surveys.change_surveycampaign` | staff permission (no `on_leave` deny); survey managers also read the responses (`surveys.results.view`) |
| `tasks.manage` | `staff` | `taskboard.change_taskrulesetting` | staff permission (no `on_leave` deny); automatic task settings and the weekly DM |

## Site gates

Added to move frontend gating off Django permission strings ([frontend-feature-gating.md](frontend-feature-gating.md)). They ship unwired, so their audience is exactly the legacy permission's; superuser-only codes use `auth_group` with no groups.

| Code | Scope | Legacy permission | Default wiring |
|------|-------|-------------------|----------------|
| `fleets.manage_any` | `staff` | `fleets.manage_any_fleet` | staff permission. Also reads agreements saved for Strategic FCs on [affiliations](../intel/affiliations.md#agreements-and-blue-in-eve) |
| `tribes.roster.view` | `affiliation` | `eveonline.add_evecharactertag` | — |
| `industry.industrialists.view` | `affiliation` | `eveonline.add_evecharactertag` | — |
| `characters.readiness` | `affiliation` | `eveonline.add_evecharactertag` | — |
| `corporations.members.view_all` | `staff` | `eveonline.view_evecorporation` | staff permission |
| `notifications.push` | `affiliation` | `subscriptions.add_usersubscription` | — |
| `learning.admin` | `staff` | `learning.change_certificate` (staff: `learning.view_certificate`) | staff permission |
| `skillsets.admin` | `staff` | `eveonline.change_eveskillset` (staff: `eveonline.view_eveskillset`) | staff permission |
| `learning.mentors` | `affiliation` | — | Alliance |
| `learning.manage` | `tribe_membership` | `learning.change_certificate` | Thinkspeak (`pulse.thinkspeak`) |
| `skillsets.manage` | `tribe_membership` | `eveonline.change_eveskillset` | Readiness (`pulse.readiness`); a data migration also granted it to the existing Thinkspeak group, so no access was lost: a superuser can remove that grant. Skill plans: import, retire, delete, link to doctrines and fittings. |
| `creators.moderate` | `tribe_membership` | `creators.change_creatoraccount` | Thinkspeak (`pulse.thinkspeak`) |
| `content.manage` | `tribe_membership` | — | Thinkspeak (`pulse.thinkspeak`), no `on_leave` deny |
| `surveys.results.view` | `staff` | `surveys.change_surveycampaign` | staff permission, the same one as `surveys.manage`: survey managers read the results (owner decision 2026-12-07; no `on_leave` deny) |
| `campaigns.coordination` | `auth_group` | — | — (superusers only; no `on_leave` deny; campaign Settings › Coordination Discord) |
| `esi_health.manage` | `auth_group` | — | — (superusers only; no `on_leave` deny; Manage › ESI health) |
| `site.debug_pages` | `auth_group` | — | — (superusers only; no `on_leave` deny) |
| `site.all_pages` | `auth_group` | — | — (superusers only; no `on_leave` deny; page finder and breadcrumbs list every page) |
| `characters.lookup` | `auth_group` | — | — (superusers only; no `on_leave` deny) |
