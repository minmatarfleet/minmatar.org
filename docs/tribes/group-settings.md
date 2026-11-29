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

A group's ranks (`TribeGroupRank`) are the ladder chiefs give members (e.g. Strategic / Skirmish FC). Chiefs add, rename, reorder and remove them. A rank's **code** is set once (from the name unless given) and stays when the rank is renamed; it is unique in the group.

Giving a rank its own **Discord role** is for the People Team (`tribes.structure.manage`, as for new tribes and groups, [tribe-structure.md](tribe-structure.md)); chiefs see it read-only. It makes an auth group named `{group} {rank}`, after the same name checks (no other auth group, stored Discord role or Discord server role with that name), and gives it to the rank's active holders; `tribes.helpers.tribe_auth_groups` keeps it in step after that. Renaming the rank renames the role. Taking the role away takes it off the holders and unlinks it; the auth group itself stays for a superuser to remove.

Removing a rank leaves its holders in the group without a rank and takes its Discord role off them.

| Method | Path | Does |
| --- | --- | --- |
| GET | `/api/tribes/groups/{id}/ranks` | the ranks, their Discord role and active holders, and `can_link_roles` |
| POST | `/api/tribes/groups/{id}/ranks` | add one: `{name, code?, sort_order?, discord_role?}` |
| PATCH | `/api/tribes/groups/{id}/ranks/{rank_id}` | `{name?, sort_order?, discord_role?}` |
| DELETE | `/api/tribes/groups/{id}/ranks/{rank_id}` | remove it |

Each returns the group's ranks. Refused with a reason (400): no name, a code the group already has, more than 20 ranks, a role name already taken; 403 for a chief asking for a Discord role. Code: `tribes/helpers/rank_edit.py`, `tribes/endpoints/ranks/`.

On the website each rank row is its own htmx form (`tribe_group_ranks_component`, `TribeGroupRanksEditor`); a form carries `role_field` only for viewers who may change Discord roles.

## Shared by every Chiefs-tab section

Each section of the tab is a `section=` of `tribe_group_settings_component`, with the shared saved/error line (`tribe-settings-section__status`). The partial takes only htmx POSTs. The endpoints load the group with `tribes.helpers.permissions.load_managed_group` (404 unknown, 403 for anyone `user_can_manage_group` refuses), raise `StructureError` for a refused change and turn it into a response with `tribes/endpoints/structure_errors.run`.
