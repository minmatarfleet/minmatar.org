# Tribe group settings for chiefs

A group's chiefs (anyone `user_can_manage_group` allows: the group's chiefs, the tribe chief, an interim chief, superusers) change these on the group page's **Settings** tab (it was the Chiefs tab; the `#chiefs` and `#settings` links both open it), without the Django admin (#3001). The tab is on the settings standard ([frontend-design.md](../frontend-design.md), "Settings pages", #3701): the sections in groups on the left (Profile: About page, Chiefs, Requirements, Ranks, Monthly goal (the Mining group only, [mining-leaderboard.md](mining-leaderboard.md)); Discord: Channel and pings, Second server, Fleet pings; Members: New members, Publishing; Superuser: Rules and switches, Member features, Locks, Change log) and one section on the right, loaded from `tribe_group_settings_component?section=`. `?section=ranks#chiefs` links straight to one. Which sections a viewer gets: `tribe_group_settings_nav` in `frontend/app/src/helpers/tribe_group_settings.ts`. Text fields save with the save bar. The admin pages stay for superusers as break-glass.

## Requirements

A pilot qualifies for a group by meeting **any one** of its requirements. Inside one requirement:

- every listed skill at its minimum level (1 to 5), **and**
- if ships are listed, owning **any one** of them, optionally only at chosen staging locations (`EveLocation.staging_active`).

The API (chiefs only, 403 otherwise):

| Method | Path | Does |
| --- | --- | --- |
| GET | `/api/tribes/groups/{id}/requirements` | the requirements, the staging locations a ship can name, and inactive ones a requirement still names (`active: false`) |
| POST | `/api/tribes/groups/{id}/requirements` | add one: `{qualifying_skills: [{skill_type_id, minimum_level}], asset_types: [{type_id, location_ids}]}` |
| PUT | `/api/tribes/groups/{id}/requirements/{requirement_id}` | replace its skills and ships |
| DELETE | `/api/tribes/groups/{id}/requirements/{requirement_id}` | remove it |

Each returns the group's requirements. A change is refused (400, with the reason) without any skill or ship, with a type that isn't a skill or ship, a level outside 1 to 5, a type listed twice, a location that isn't staging, or more than 20 requirements, 20 skills or 50 ships. Missing `EveType` rows load from ESI inside the request (`ensure_eve_types(..., raise_on_error=True)`, one call per type not stored yet, at most 70); when ESI fails nothing is saved and the answer is 502 "ESI didn't answer…", never "isn't a ship". Code: `tribes/helpers/requirement_edit.py`, `tribes/endpoints/requirements/`. Each change writes an audit entry with what changed (`Requirement 12 of Capitals / Dreads: Minmatar Dreadnought V; Naglfar -> Minmatar Dreadnought III; Naglfar @ Amamake - Staging`).

Requirements are checked live: a change applies to new applications at once, and current members who no longer meet any requirement show as not qualifying (the member audit acts on that flag), though nobody is removed. Removing the last requirement opens the group to every eligible pilot; the remove dialog says so. Ship requirements also define the qualifying hulls for the Capitals and Blops reports (`tribes/reports/queries/capitals.py`, `tribes/reports/queries/blops.py`) and the tribe About page's capital line (`tribes/helpers/about.py`), so a chief's change shows there too.

Saving an existing requirement keeps an asset type the admin stored that isn't a ship. A staging location that is no longer active shows by name under that ship, ticked and marked "no longer a staging": unticking it removes it, and no requirement can add one.

On the website the editor is a plain htmx form, the `requirements` section of `tribe_group_settings_component` (`helpers/fetching/tribe_group_requirements_section.ts`, `TribeGroupRequirementsEditor`): adding or removing a row posts the form back and the section renders again (`helpers/tribe_group_requirements.ts`). The list shows each requirement the way the group page does (`TribalGroupRequirements`).

## Ranks

A group's ranks (`TribeGroupRank`) are the ladder chiefs give members (e.g. Strategic / Skirmish FC). Chiefs add, rename, reorder and remove them, except as below. A rank's **code** is set once (from the name unless given) and stays when the rank is renamed; it is unique in the group.

**Renaming a rank never renames its Discord role**: roles such as "Strategic FC" are referenced elsewhere. Anything that touches the role is for the People Team (`tribes.structure.manage`, as for new tribes and groups, [tribe-structure.md](tribe-structure.md)): giving a rank a role, taking it off, and removing a rank that has one. Chiefs see the role. The People Team reaches the ranks without leading the group (`load_managed_group(..., allow_structure=True)`), so **anyone with that permission can add, rename, reorder and remove ranks on every group**, and the Settings tab shows them the Ranks section.

A new role is an auth group named as the People Team types it (`role_name`; blank means `{group} {rank}`), after the same name checks (no other auth group, stored Discord role or Discord server role with that name). Taking a role off unlinks it and leaves the auth group; the rank remembers it (`unlinked_group`), and linking again gives back that same role. Removing a rank leaves its holders in the group without a rank and takes its role off them; the auth group stays for a superuser to remove.

Holders get or lose the role **after** the change commits (`tribes.tasks.sync_rank_role`, `tribes/helpers/rank_roles.py`), one pilot at a time. The task compares with the ranks held now, so running late or twice does no harm. A pilot Discord refuses (no linked Discord, left the server, 403, timeout) is logged and skipped: the change stands, and the task retries just those pilots with backoff (1, 2, 4 … 32 minutes, about an hour), then logs an error and gives up. Until a removal goes through, the pilot keeps the rank's auth group (fail-closed).

| Method | Path | Does |
| --- | --- | --- |
| GET | `/api/tribes/groups/{id}/ranks` | the ranks, their Discord role and active holders, and `can_link_roles` |
| POST | `/api/tribes/groups/{id}/ranks` | add one: `{name, code?, sort_order?, discord_role?, role_name?}` |
| PATCH | `/api/tribes/groups/{id}/ranks/{rank_id}` | `{name?, sort_order?, discord_role?, role_name?}` |
| DELETE | `/api/tribes/groups/{id}/ranks/{rank_id}` | remove it |

Each returns the group's ranks. Refused with a reason (400): no name, a code the group already has, more than 20 ranks, an order outside 0 to 1,000,000, a role name already taken; 403 for a chief doing any of the Discord-role changes above; 502 when Discord fails while a new role is made. Every change writes an audit entry. Code: `tribes/helpers/rank_edit.py`, `tribes/endpoints/ranks/`.

On the website each rank row is its own htmx form, the `ranks` section of `tribe_group_settings_component` (`helpers/fetching/tribe_group_ranks_section.ts`, `TribeGroupRanksEditor`); a form carries `role_field` only for viewers who may change Discord roles. Taking a role off is its own `op=unlink` with a confirm dialog, so saving a row never strips a role. An unknown op, or a save, unlink or delete without a valid rank, is a 400.

## Giving members a rank

Chiefs give a member a rank, move them to another, or clear it on the group's **Members** tab (#3317): **Change ranks** shows a rank picker under each member, and picking one saves it. Chiefs give and take ranks **without** a Discord role. A rank with one grants site permissions (such as Strategic FC) and a role, so **giving** it, including moving a member onto it, is for the People Team (`tribes.structure.manage`). **Taking** a member off it is open to chiefs too: clearing the rank, or moving them to a rank without a role (decided on #3462). For a chief, the role-carrying ranks other than the member's current one are disabled in the picker, and a member holding one shows a hint that only the People Team gives it back. The People Team gets the picker on every group's Members tab, as on the Ranks section.

The **Fleet Commanders** group (`pulse.fleet-commanders`) has its own Members tab (#3702): the commanders in tiers, one per rank, highest first (`FleetCommandersList`, from `GET /api/fleets/commanders`), with timezone chips that filter the cards. It shows to viewers who can see the roster and fleets (`tribes.roster.view` and `fleets.view`); anyone else, or a failed or empty fetch, gets the plain roster. **Change ranks** opens the usual rank editor (`view=commanders` on the members partial keeps it open after each change), and **Done** reloads the page so the tiers show the new ranks. It is the only commanders roster: the old Fleets › Commanders address (`/fleets/commanders/`) redirects here (#3711). Every other group keeps the plain Members tab.

| Method | Path | Does |
| --- | --- | --- |
| PATCH | `/api/tribes/groups/{id}/memberships/{membership_id}/rank` | `{rank_id}` (one of the group's ranks, or `null` for none); returns `{membership_id, rank_id, rank_name}` |

404 for a membership or rank of another group; 400 for a membership that isn't active; 403 for a chief giving a rank with a Discord role. Picking the rank the member already holds changes nothing. Each change writes an audit entry (`Gave Pilot rank Trainee in Pulse / FCs`, `Moved Pilot from rank Trainee to Skirmish FC in …`, `Cleared rank Skirmish FC of Pilot in …`). The roster (`GET /api/tribes/{tribe_id}/groups/{id}/roster`) carries each row's `membership_id` for this. Code: `assign_rank` in `tribes/helpers/rank_edit.py`, `tribes/endpoints/ranks/patch_membership_rank.py`.

The member's role follows through the membership save (`tribes.signals` → `sync_membership_rank_auth_groups`), in the same transaction: when Discord refuses the role, the rank is not changed and the answer is 502. The Django admin stays as break-glass for superusers.

On the website the tab is `TribeGroupMembersGallery`; each picker is an htmx form posting to `tribe_group_members_component?membership=<id>`, which renders the tab again with a toast that names the pilot and the rank (`helpers/fetching/tribe_group_members_section.ts`, options from `helpers/tribe_member_ranks.ts`). Opening and closing the pickers is Alpine state on the tab.

## Discord channel

**Only superusers choose a group's or a tribe's Discord channel**, on the site, in the Django admin and through an assistant (`can_link_channel`, `set_group_channel`). BearThatCares, Dec 24, 2026: "I don't want tribe chiefs to be able to snoop into other channels". Chiefs see the channel's name and keep the other settings of the section. The list of text channels, which includes private ones by name, is whole for superusers and holds only their own groups' channels for chiefs. The channel search in Admin is for whoever runs the help ticket settings. Voice channels are still listed for anyone who may create an event, which picks one.

## External Discord server

A group can have a second Discord server (`TribeExternalGuild`, e.g. Pulse / Fishermen): its active members can join it from the site and get its member role there (`tribes/helpers/external_guild.py`).

The sync runs every 15 minutes. It gives the member role when it is missing and names each member `[FL33T] <main character>`. When Discord refuses a rename (the bot lacks Manage Nicknames there, or the member ranks above it), it asks again after a day, so names can take a day to follow a permission fix.

**The bot never mass-kicks.** A member who leaves the group is kicked only if the binding itself added them to that server (`TribeExternalGuildSeat.invited`, set when joining through the site adds them). Anyone who was already there, or joined on their own, only loses the member role. Seats from before this field count as not invited. Nothing is ever removed from the alliance server.

The binding can hand out a role on another server, so **the People Team** (`tribes.structure.manage`) sets it, without having to lead the group (`load_managed_group(..., allow_structure=True)`); chiefs see it read-only (server, member role, alerts channel, on or off, live seats, and seats the bot couldn't remove, which are also the chiefs' task). Seats (`TribeExternalGuildSeat`) are sync state and stay admin-only.

- **Adding the bot:** the People Team picks what it may do and adds it from the same section; afterwards the list changes it ([discord-bot-permissions.md](../auth/discord-bot-permissions.md)). Where it may not remove people, someone who leaves only loses the member role; where it may not name members, names are left alone.
- The server is one the bot is in (`DiscordGuild.is_active`), not the alliance's own, not bound to another group, and not a corporation's or tribe's own server (binding one would stop its role sync, `discord.guild_roles._protected`).
- The member role is one the bot may give, read live from Discord (`discord.guild_roles.assignable_roles`): below the bot's top role, not `@everyone` or managed, and granting no moderation right, since every member gets it (Administrator, Manage Server, Manage Roles, Manage Channels, Manage Messages, Manage Webhooks, Manage Nicknames, Mention Everyone, Ban, Kick or Moderate Members).
- The alerts channel, optional, is one of that server's text channels, read live; without one the bot DMs the chief.
- A binding is switched off, never deleted. **Off pauses**: nothing is synced and nobody is removed. It can be switched off even after the bot has left the server.
- After a server or role change, people who already joined keep what they have: the old role stays and nobody is removed (the owner's decision on #3281). Moving a binding to another server leaves everyone on the old one as they are (the old seats are closed without a call to Discord). Changing the member role gives seated members the new role and leaves the old one on them.
- Switched on, members without a seat are invited by DM at most 20 per reconcile (every 15 minutes), so a group of 200 takes about two and a half hours.
- Each save writes an audit entry (who, server, role, on or off). A seat the bot couldn't remove is a chiefs' task even if the binding is off.

| Method | Path | Does |
| --- | --- | --- |
| GET | `/api/tribes/groups/{id}/external-guild` | the binding, the servers it could use (People Team), `can_edit` |
| GET | `/api/tribes/groups/{id}/external-guild/options?guild_id=` | a server's roles and text channels (People Team) |
| PUT | `/api/tribes/groups/{id}/external-guild` | `{guild_id, member_role_id, alert_channel_id?, is_active}` (People Team) |

Snowflakes travel as strings. Code: `tribes/helpers/external_guild_edit.py`, `tribes/endpoints/group_external_guild/`. On the website it is the `external_guild` section of `tribe_group_settings_component` (`helpers/fetching/tribe_group_external_guild_section.ts`).

The Fishermen binding is still seeded by `seed_fishermen_external_guild` (`FISHERMEN_*` in `external_guild.py`): it creates the binding only when the group has none and never changes one, so site edits stand. It can be removed once production's binding is confirmed.

## Shared by every Chiefs-tab section

Each section of the tab is a `section=` of `tribe_group_settings_component`, with the shared saved/error line (`tribe-settings-section__status`). The partial takes only htmx POSTs. The endpoints load the group with `tribes.helpers.permissions.load_managed_group` (404 unknown, 403 for anyone `user_can_manage_group` refuses), raise `StructureError` for a refused change and turn it into a response with `tribes/endpoints/structure_errors.run`.

## About page

Chiefs edit the group's short description and its About write-up (markdown) in the **About page** section of the Settings tab: `PATCH /api/tribes/groups/{id}/about` with `{description, content}`, either optional (`description` up to 2000 characters, `content` up to 20,000). 403 for anyone `user_can_manage_group` refuses, including a chief of another tribe. The text is stored as written and rendered escaped. The guides on the Guides tab are not edited here: they live in the site's guide catalogue and the group only links to them. Code: `update_group_about` in `tribes/helpers/config.py`.

## Superuser configuration

Holders of `tribes.configure` (a `staff` feature: the `tribes.change_tribegroup` permission, and superusers) change what a chief must not. The Settings tab shows these sections only to them (gate `tribes.configure`), and the API refuses everyone else (403, anonymous 401). Holders also pass the `tribes.structure.manage` checks, so one person can create tribes and groups.

| Method | Path | Does |
| --- | --- | --- |
| GET | `/api/tribes/groups/{id}/config` | join rules, switches, the grantable features, `can_grant` (whether the viewer may change them), the affiliations and token types to pick from |
| PATCH | `/api/tribes/groups/{id}/rules` | `required_token_type` (`""` clears it), `require_off_trial`, `allowed_affiliation_ids`, `invite_only`, `posts_enabled`, `fleets_enabled`, `events_enabled`, `allow_open_fleets`, `allow_alliance_posts`, `roster_hidden`; every field optional |
| PUT | `/api/tribes/groups/{id}/grants` | `{code, granted}`: give or take a pilot feature for the group's members. **Superusers only** (403 for staff holding `tribes.configure`) |
| PUT | `/api/tribes/groups/{id}/requirements/{requirement_id}/lock` | `{locked}` |
| PUT | `/api/tribes/groups/{id}/ranks/{rank_id}/lock` | `{locked}` |
| PATCH | `/api/tribes/{tribe_id}/settings` | a tribe's `description`, `discord_channel_id` (superusers only) and `discord_guild_id` (null clears the last two) |
| GET | `/api/tribes/config-log?tribe_id=&group_id=&limit=&offset=` | the configuration log, newest first (limit up to 100) |

- **Switches.** `PATCH /groups/{id}/publishing` no longer lets a chief flip `fleets_enabled`, `events_enabled`, `allow_open_fleets` or `allow_alliance_posts` (403). Sending the current value back is not a change, so older forms keep working. The settings form no longer shows these four; they live in the Rules section.
- **Invite only** (`invite_only`, any group). Nobody can apply: `can_apply` is false for everyone and `POST .../memberships` answers 400. Pilots join by accepting an invite ([tribe-invitations.md](tribe-invitations.md)). The group page says Invite only, and whoever manages the group gets **Invite members** at the top right. Applications already waiting stay for the chiefs to decide.
- **Posts** (`posts_enabled`), like Fleets and Events: off hides the Posts tab and nobody, chiefs included, can post as the group. Posts already published stay in the news.
- **Hide members** (`roster_hidden`, any group). Only the group's active members and the people who manage it see names and portraits: the roster, the showcase, the About page's pilots and corporations, and `GET /api/fleets/commanders` for the Fleet Commanders group. Everyone else sees a count. The chiefs stay named to anyone who can see alliance rosters (`tribes.roster.view`).
- **Grants.** Granting and revoking is the one `tribes.configure` action reserved to superusers (owner decision): staff with `tribes.change_tribegroup` keep join rules, switches, locks, tribe settings and structure, and see the grants read-only (`can_grant` is false in the config response, the Pilot features section shows no Save button). The features a group can be given are the `tribe_membership`-scoped ones in `groups/features/registry.py`: every active member holds the feature when the group is in the feature's `PilotFeature.tribe_groups`. Other scopes can't be granted here (400): adding a group to a chief-scoped feature would narrow it to that group. A feature `sync_pilot_features` hasn't created yet answers 409.
- **Locks.** A locked requirement or rank can't be replaced, renamed, reordered or removed by anyone without `tribes.configure` (403), chiefs and People Team alike. Chiefs can still add new ones, and their list shows a "Locked by a superuser" note. `requirement.locked` and `rank.locked` are in the group payload.
- **External Discord server.** Binding a group to a second server stays with `tribes.structure.manage` (or `tribes.configure`), see above.
- **Create, rename, archive.** Tribes and groups are created, renamed and archived through the structure endpoints ([tribe-structure.md](tribe-structure.md)); the tribes admin page at `/alliance/tribes/admin/` (linked from the tribes index for `tribes.configure`) lists every tribe and group, creates them, edits a tribe's description, Discord server and channel, and shows the latest log rows. **New tribe** on that page also takes the Discord server and channel (`POST /api/tribes/` with `discord_guild_id` / `discord_channel_id`; those two need `tribes.configure`, People Team gets 403 and nothing is created). Holders also see Rename, New group and Archive on the tribe and group pages.

### The configuration log

Every configuration change writes a `TribeConfigChange` row (who, a short `action`, a one-line summary, the tribe and group, the values before and after, when) next to the site-wide audit entry. Rows are only added. It records structure changes, rules, switches, grants, locks, tribe settings, About edits, requirement and rank edits, the external server binding and chiefs stepping down. Tribe configuration changes by a chief (requirements, ranks, About) are logged too, so a superuser can see what a lock was needed for. Code: `tribes/helpers/config_log.py`, `tribes/helpers/config.py`, `tribes/endpoints/configuration/`.

## Stepping down

A chief leaves their seat from the Chiefs section of the Settings tab (**Step down**): `POST /api/tribes/{tribe_id}/groups/{group_id}/chief/step-down` (or `/api/tribes/{tribe_id}/chief/step-down` for the tribe chief, with a **Step down** button on the tribe page, `tribe.can_step_down`), body `{successor_user_id?}`. The seat is emptied at once; the group is led by its interim chief until someone is appointed ([interim-chiefs.md](interim-chiefs.md)). A chief can never seat a successor. Naming one only adds a **pending offer** (`TribeChiefVolunteer.nominated_by` is the chief who named them) and tells the executor through the notification system (`tribes.chief_stepped_down`: website on by default, a Discord DM only if the executor turns it on in their notification settings; never an unsolicited DM). The executor appoints it with the existing flow; a structure manager can still seat anyone directly. The successor must be an active member of the group (the tribe, for the tribe seat) and not the chief themselves; otherwise nothing changes. A pilot who isn't a chief of that seat gets 403, and the successor search (`GET /chief-candidates?tribe_group_id=` or `?tribe_id=`) is open to the group's seated chiefs for their own members, and to the tribe's chief for the tribe's members, only.

