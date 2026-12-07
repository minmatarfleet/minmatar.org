# Tribe group settings for chiefs

A group's chiefs (anyone `user_can_manage_group` allows: the group's chiefs, the tribe chief, an interim chief, superusers) change these on the group page's **Chiefs** tab, without the Django admin (#3001). The admin pages stay for superusers as break-glass.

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

**Renaming a rank never renames its Discord role**: roles such as "Strategic FC" are referenced elsewhere. Anything that touches the role is for the People Team (`tribes.structure.manage`, as for new tribes and groups, [tribe-structure.md](tribe-structure.md)): giving a rank a role, taking it off, and removing a rank that has one. Chiefs see the role. The People Team reaches the ranks without leading the group (`load_managed_group(..., allow_structure=True)`), so **anyone with that permission can add, rename, reorder and remove ranks on every group**, and the Chiefs tab shows them the Ranks section.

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

| Method | Path | Does |
| --- | --- | --- |
| PATCH | `/api/tribes/groups/{id}/memberships/{membership_id}/rank` | `{rank_id}` (one of the group's ranks, or `null` for none); returns `{membership_id, rank_id, rank_name}` |

404 for a membership or rank of another group; 400 for a membership that isn't active; 403 for a chief giving a rank with a Discord role. Picking the rank the member already holds changes nothing. Each change writes an audit entry (`Gave Pilot rank Trainee in Pulse / FCs`, `Moved Pilot from rank Trainee to Skirmish FC in …`, `Cleared rank Skirmish FC of Pilot in …`). The roster (`GET /api/tribes/{tribe_id}/groups/{id}/roster`) carries each row's `membership_id` for this. Code: `assign_rank` in `tribes/helpers/rank_edit.py`, `tribes/endpoints/ranks/patch_membership_rank.py`.

The member's role follows through the membership save (`tribes.signals` → `sync_membership_rank_auth_groups`), in the same transaction: when Discord refuses the role, the rank is not changed and the answer is 502. The Django admin stays as break-glass for superusers.

On the website the tab is `TribeGroupMembersGallery`; each picker is an htmx form posting to `tribe_group_members_component?membership=<id>`, which renders the tab again with a saved / error line (`helpers/fetching/tribe_group_members_section.ts`, options from `helpers/tribe_member_ranks.ts`). Opening and closing the pickers is Alpine state on the tab.

## External Discord server

A group can have a second Discord server (`TribeExternalGuild`, e.g. Pulse / Fishermen): its active members can join it from the site and get its member role there (`tribes/helpers/external_guild.py`).

**The bot never mass-kicks.** A member who leaves the group is kicked only if the binding itself added them to that server (`TribeExternalGuildSeat.invited`, set when joining through the site adds them). Anyone who was already there, or joined on their own, only loses the member role. Seats from before this field count as not invited. Nothing is ever removed from the alliance server.

The binding can hand out a role on another server, so **the People Team** (`tribes.structure.manage`) sets it, without having to lead the group (`load_managed_group(..., allow_structure=True)`); chiefs see it read-only (server, member role, alerts channel, on or off, live seats, and seats the bot couldn't remove, which are also the chiefs' task). Seats (`TribeExternalGuildSeat`) are sync state and stay admin-only.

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
