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

## Shared by every Chiefs-tab section

Each section of the tab is a `section=` of `tribe_group_settings_component`, with the shared saved/error line (`tribe-settings-section__status`). The partial takes only htmx POSTs. The endpoints load the group with `tribes.helpers.permissions.load_managed_group` (404 unknown, 403 for anyone `user_can_manage_group` refuses), raise `StructureError` for a refused change and turn it into a response with `tribes/endpoints/structure_errors.run`.
