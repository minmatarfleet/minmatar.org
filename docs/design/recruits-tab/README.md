# Recruits tab: following up on accepted pilots

Status: built in #4111; how it works is in [recruits.md](../../applications/recruits.md). Pilots, faces, corporations and dates on the screens are made up.

A CEO, director or recruiter opens this tab to see how the pilots they accepted are getting on, and to message one.

**CEO or director**

![The Recruits tab for a CEO or director, with who recruited each pilot](leader.webp)

**Recruiter**

![The Recruits tab for a recruiter, with only the pilots they accepted](recruiter.webp)

**CEO or director on a phone, 390px**

<img src="phone.webp" width="390" alt="The Recruits tab for a CEO or director at 390px">

## Structure

- **Where:** the fourth tab of Corporation applications, after Active, Records and Links. All four are drawn. A tab someone can't open
  isn't shown to them.
- **Rows:** pilots accepted in the last 6 months, newest first.
- **CEOs and directors** see every pilot accepted into the corporations they lead. The corporation picker is there when they lead
  more than one. When they also review applications, it is always there and its last option is "Pilots you accepted"
  ([which list opens first](../../applications/recruits.md#which-list-opens-first)).
- **Other recruiters** see only the pilots they accepted, without "Recruited by" and without the picker.
- **Recruited by:** whoever pressed Accept, or "Not recorded".
- **Message:** opens the pilot's Discord profile. The site sends nothing. A pilot who has left has no button.

## Status

| Status | When |
| --- | --- |
| Accepted, not in game yet | Accepted on the site, not in the corporation in game |
| Day 9 of trial | On trial |
| On leave | On leave |
| Member since Dec 22 | A full member. Associate corporations have no trial, so it is the date the pilot joined |
| Now in Example Corp Two | Moved to another of our corporations |
| Left | Joined the corporation and has since left, without moving to another of ours |

## Sizes and style

| Element | Desktop | Phone |
| --- | --- | --- |
| List | The 72rem column | 16 from each edge |
| Row | 72 high. Columns: rest, 240 (recruited by), 320 (status), 112 (button) | Portrait, then name, status and recruiter on three lines, with the button on the right |
| Portrait | 40 | 40 |

Sizes are in pixels: use the nearest token. The page is the list layout of [page-layouts](../page-layouts/README.md). Status is
plain text, and "Not recorded" and "Left" are grey. The button is the site's grey one, because the page has no main action.

**Not drawn:** a list with nobody in it, which uses the site's empty state.

## Out of scope

Pilots who joined in game without an application, reminders, recruiter totals or rankings, and any change to who may accept or
promote.
