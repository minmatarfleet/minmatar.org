# Skill plans

A skill plan is an `EveSkillset` (name, one "Skill Name Level" per line, total skill points). **Readiness owns skill
plans**: the pilot feature `skillsets.manage` defaults to the Readiness tribe group (`pulse.readiness`). Migration
`learning.0009` granted it to Readiness on existing deployments and left Thinkspeak's grant alone, so nobody lost
access; a superuser can remove the Thinkspeak grant in the admin.

## What managers can do

All of it needs `skillsets.manage`, is written through `/api/learning/manage` and writes an audit entry.

| Action | Endpoint |
| --- | --- |
| Create, edit, retire or restore (`active`) | `POST /skillsets`, `PUT /skillsets/{id}` |
| Import from EVE's plan text (preview only, nothing saved) | `POST /skillsets/import-preview` |
| Delete (refused while a live doctrine or fitting links it) | `DELETE /skillsets/{id}` |
| Link from the plan | `POST /skillsets/{id}/links`, `DELETE /skillsets/{id}/links/{link_id}` |
| Set a doctrine's required and recommended plan | `GET\|PUT /doctrines/{id}/skill-plans` |
| Set a fitting's plan | `GET\|PUT /fittings/{id}/skill-plan` |

Code: one file per endpoint in `backend/learning/endpoints/skill_plans/` (the write views register on the manage router,
the pilot views on `/api/learning/skill-plans`; shared helpers in `common.py`).

The UI is Manage → Learning → Skill plans (import, retire, delete and links in an open row) and the **Skill plans**
panel on the doctrine edit page.

- **Import** reads one `Skill Name Level` per line, level `1`-`5` or `I`-`V`. Every bad line is reported with its line
  number (no level, bad level, unknown skill, too long); at most 500 lines and 20,000 characters. A skill listed twice
  keeps its highest level. Saving goes through the normal create call.
- **Links** are `learning.SkillPlanLink`: a doctrine has at most one `required` and one `recommended` plan, a fitting
  has at most one plan. The plan foreign key is protected. A retired plan cannot be newly linked, and is hidden from
  pilots (`/api/eveonline/characters/{id}/skillsets` and the views below).
- **Delete** names the linked doctrines and fittings when it refuses (HTTP 409). Links to removed doctrines or fittings
  do not block it.

## What pilots see

An opened fit (the `FittingView` and the fitting page, `FittingDetails`) shows what to train until it is Ready to fly (`minimum`) or
Fully trained (`minimum` and `optimal` together) to everyone, from `GET /api/fittings/{id}/skill-plan`: the total skill
points signed out, and signed in only what the pilot's character has left, from the level they have (`have`), and how long
that takes. It also shows whether it fits with one of the pilot's own characters (`docs/fittings.md`, "What an opened fit answers").

`GET /api/learning/skill-plans/fittings/{id}` gives a signed-in pilot their own characters against the plan. A character
the engine has not rated yet is "not rated", not unable.
