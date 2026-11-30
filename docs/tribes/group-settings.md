# Tribe group settings for chiefs

A group's chiefs (anyone `user_can_manage_group` allows: the group's chiefs, the tribe chief, an interim chief, superusers) change these on the group page's **Chiefs** tab, without the Django admin (#3001). The admin pages stay for superusers as break-glass.

## Requirements

A pilot qualifies for a group by meeting **any one** of its requirements. Inside one requirement:

- every listed skill at its minimum level (1 to 5), **and**
- if ships are listed, owning **any one** of them, optionally only at chosen staging locations (`EveLocation.staging_active`).

The API (chiefs only, 403 otherwise):

| Method | Path | Does |
| --- | --- | --- |
| GET | `/api/tribes/groups/{id}/requirements` | the requirements and the staging locations a ship can name |
| POST | `/api/tribes/groups/{id}/requirements` | add one: `{qualifying_skills: [{skill_type_id, minimum_level}], asset_types: [{type_id, location_ids}]}` |
| PUT | `/api/tribes/groups/{id}/requirements/{requirement_id}` | replace its skills and ships |
| DELETE | `/api/tribes/groups/{id}/requirements/{requirement_id}` | remove it |

Each returns the group's requirements. A change is refused (400, with the reason) without any skill or ship, with a type that isn't a skill or ship, a level outside 1 to 5, a type listed twice, a location that isn't staging, or more than 20 requirements, 20 skills or 50 ships. Missing `EveType` rows load from ESI (`ensure_eve_types`). Code: `tribes/helpers/requirement_edit.py`, `tribes/endpoints/requirements/`. Each change writes an audit entry.

Changes apply to new applications; current members stay.

On the website the editor is a plain htmx form, the `requirements` section of `tribe_group_settings_component` (`helpers/fetching/tribe_group_requirements_section.ts`, `TribeGroupRequirementsEditor`): adding or removing a row posts the form back and the section renders again (`helpers/tribe_group_requirements.ts`). The list shows each requirement the way the group page does (`TribalGroupRequirements`).

## Ranks

A group's ranks (`TribeGroupRank`) are the ladder chiefs give members (e.g. Strategic / Skirmish FC). Chiefs add, rename, reorder and remove them, except as below. A rank's **code** is set once (from the name unless given) and stays when the rank is renamed; it is unique in the group.

Anything that touches a rank's **Discord role** is for the People Team (`tribes.structure.manage`, as for new tribes and groups, [tribe-structure.md](tribe-structure.md)): giving a rank a role or taking it away, renaming a rank that has one (it renames the live role, as renaming a group does), and removing a rank that has one (it takes the role off every holder). Chiefs see the role read-only and can still reorder the rank. The People Team reaches the ranks without leading the group (`load_managed_group(..., allow_structure=True)`), and the Chiefs tab shows them the Ranks section. It makes an auth group named `{group} {rank}`, after the same name checks (no other auth group, stored Discord role or Discord server role with that name), and gives it to the rank's active holders; `tribes.helpers.tribe_auth_groups` keeps it in step after that. Renaming the rank renames the role. Taking the role away takes it off the holders and unlinks it; the auth group itself stays for a superuser to remove. Holders get the role through `sync_membership_rank_auth_groups`.

Removing a rank leaves its holders in the group without a rank and takes its Discord role off them.

| Method | Path | Does |
| --- | --- | --- |
| GET | `/api/tribes/groups/{id}/ranks` | the ranks, their Discord role and active holders, and `can_link_roles` |
| POST | `/api/tribes/groups/{id}/ranks` | add one: `{name, code?, sort_order?, discord_role?}` |
| PATCH | `/api/tribes/groups/{id}/ranks/{rank_id}` | `{name?, sort_order?, discord_role?}` |
| DELETE | `/api/tribes/groups/{id}/ranks/{rank_id}` | remove it |

Each returns the group's ranks. Refused with a reason (400): no name, a code the group already has, more than 20 ranks, an order outside 0 to 1,000,000, a role name already taken; 403 for a chief doing any of the Discord-role changes above; 502 when Discord fails. Every change writes an audit entry. Code: `tribes/helpers/rank_edit.py`, `tribes/endpoints/ranks/`.

On the website each rank row is its own htmx form, the `ranks` section of `tribe_group_settings_component` (`helpers/fetching/tribe_group_ranks_section.ts`, `TribeGroupRanksEditor`); a form carries `role_field` only for viewers who may change Discord roles. An unknown op, or a save or delete without a valid rank, is a 400.

## External Discord server

A group can have a second Discord server (`TribeExternalGuild`, e.g. Pulse / Fishermen): its active members can join it from the site and get its member role there, and the bot removes the seats of members who leave the group (`tribes/helpers/external_guild.py`).

The binding can hand out a role on another server, so **the People Team** (`tribes.structure.manage`) sets it, without having to lead the group (`load_managed_group(..., allow_structure=True)`); chiefs see it read-only (server, alerts channel, on or off, live seats, and seats the bot couldn't remove, which are also the chiefs' task). Seats (`TribeExternalGuildSeat`) are sync state and stay admin-only.

- The server is one the bot is in (`DiscordGuild.is_active`), not the alliance's own, not bound to another group, and not a corporation's or tribe's own server (binding one would stop its role sync, `discord.guild_roles._protected`).
- The member role is one the bot may give, read live from Discord (`discord.guild_roles.assignable_roles`): below the bot's top role, not `@everyone` or managed, and granting no moderation right (Administrator, Manage Server, Manage Roles, Ban or Kick Members).
- The alerts channel, optional, is one of that server's text channels; without one the bot DMs the chief.
- A binding is switched off, never deleted. A switched-off binding **drains**: the reconcile removes its seats. Moving it to another server, or giving it another member role, is refused while members still have seats (the bot only adds the member role, so a new role would leave the old one on everyone): switch it off and wait for the seats to clear. The bound server can always be switched off, even if the bot has left it.

| Method | Path | Does |
| --- | --- | --- |
| GET | `/api/tribes/groups/{id}/external-guild` | the binding, the servers it could use (People Team), `can_edit` |
| GET | `/api/tribes/groups/{id}/external-guild/options?guild_id=` | a server's roles and text channels (People Team) |
| PUT | `/api/tribes/groups/{id}/external-guild` | `{guild_id, member_role_id, alert_channel_id?, is_active}` (People Team) |

Snowflakes travel as strings. Code: `tribes/helpers/external_guild_edit.py`, `tribes/endpoints/group_external_guild/`. On the website it is the `external_guild` section of `tribe_group_settings_component` (`helpers/fetching/tribe_group_external_guild_section.ts`).

The Fishermen binding is still seeded by `seed_fishermen_external_guild` (`FISHERMEN_*` in `external_guild.py`): it creates the binding only when the group has none and never changes one, so site edits stand. It can be removed once production's binding is confirmed.

## Shared by every Chiefs-tab section

Each section of the tab is a `section=` of `tribe_group_settings_component`, with the shared saved/error line (`tribe-settings-section__status`). The partial takes only htmx POSTs. The endpoints load the group with `tribes.helpers.permissions.load_managed_group` (404 unknown, 403 for anyone `user_can_manage_group` refuses), raise `StructureError` for a refused change and turn it into a response with `tribes/endpoints/structure_errors.run`.
