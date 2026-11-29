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

Each returns the group's requirements. A change is refused (400, with the reason) without any skill or ship, with a type that isn't a skill or ship, a level outside 1 to 5, a type listed twice, a location that isn't staging, or more than 20 requirements, 20 skills or 50 ships. Missing `EveType` rows load from ESI (`ensure_eve_types`). Code: `tribes/helpers/requirement_edit.py`, `tribes/endpoints/requirements/`.

Changes apply to new applications; current members stay.

On the website the editor is a plain htmx form (`tribe_group_requirements_component`, `TribeGroupRequirementsEditor`): adding or removing a row posts the form back and the partial renders it again (`helpers/tribe_group_requirements.ts`).
