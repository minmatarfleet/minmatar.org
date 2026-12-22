# Character roles

What each of a pilot's characters is for: Damage, Logistics, Support, Dreadnought, Carrier, FAX, Hauler, Industry. Pilots set them on `/account/tags/` (Account details, a character's menu, Roles), one grid for every character. The approved screens are in `docs/design/character-roles/`.

## Data

- `EveTag` is a role and `EveCharacterTag` gives it to a character. `EveTag.description` is the role's stable name in code (`dps`, `logistics`, `support`, `dread`, `carrier`, `fax`, `hauler`, `industry`); `title` is what pilots read. A role added in the admin shows last in the grid, without an icon.
- `EveCharacter.roles_set_by` says who chose the roles: empty (nobody yet), `skills`, or `person`.

## Filled in from skills

When a character's skills sync (`update_character_skills`), `fill_roles_from_skills` in `backend/eveonline/helpers/characters/roles.py` gives it the roles its skills earn, only while it has no roles and `roles_set_by` is empty. Any change by a person sets `person`, and the character is never filled in again, even if they clear every role. A character whose skills earn nothing is tried again on the next sync.

| Role | Skills |
| --- | --- |
| Damage | a medium or large tech II weapon specialization at III |
| Logistics | Logistics Cruisers or Logistics Frigates at IV |
| Support | Interdictors, Recon Ships, Command Ships or Heavy Interdiction Cruisers at V |
| Dreadnought | a racial dreadnought skill at III |
| Carrier | a racial carrier skill at III and Fighters at IV |
| FAX | a racial carrier skill at III and Tactical Logistics Reconfiguration at IV |
| Hauler | a racial or ORE freighter skill at III, or Jump Freighters at I |
| Industry | Exhumers at I, Advanced Industry at IV, Advanced Mass Production at I, or Mass Reactions at III |

The levels were checked on 2026-12-22 against the 3,349 characters with skills whose roles pilots had set. "Right" is the share of characters the rule picks that have the role; "found" is the share of characters with the role that the rule picks.

| Role | Right | Found |
| --- | --- | --- |
| Damage | 75% | 79% |
| Logistics | 69% | 73% |
| Support | 68% | 39% |
| Dreadnought | 74% | 89% |
| Carrier | 66% | 78% |
| FAX | 56% | 74% |
| Hauler | 56% | 51% |
| Industry | 68% | 59% |

Lower levels found more characters but were wrong more often, and a wrong tick costs the pilot a click. Of the 2,557 characters with skills and no roles that day, 1,424 earn at least one.

## API

- `GET /api/eveonline/characters/roles`: the caller's characters, main first, with `role_ids` and `filled_from_skills`.
- `POST /api/eveonline/characters/{character_id}/tags` adds roles, `DELETE .../tags/{tag_id}` removes one, `PUT .../tags` replaces them all. The grid adds or removes one role per click, so two quick clicks can't undo each other.
