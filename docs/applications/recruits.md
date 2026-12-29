# Recruits

Corporation applications > Recruits shows how the pilots accepted in the last 6 months are getting on (#4111), newest accepted first,
with a link to message each one. The design is in [recruits-tab](../design/recruits-tab/README.md).

## Who sees what

- **CEOs and directors** see everyone accepted into one corporation they lead, and who accepted each pilot. With several, it starts
  on their main's corporation and they pick another. These are the corporations in `led_corporations` of `GET /api/users/me/gates`:
  FL33T and BUILD, without the holding corporation. They have the Active, Records and Recruits tabs, for the corporations they lead.
  Links also needs `applications.manage`.
- **Everyone else with `applications.manage`** sees only the pilots they accepted, into any corporation, and no recruiter names.
- **Someone who leads a corporation and has `applications.manage`** gets both: "Pilots you accepted" is the picker's last option,
  also when they lead one corporation. Many recruiters lead a small alt corporation while their main recruits for another.

## Which list opens first

For someone with both, until they pick one:

- Their main is in a corporation they lead: that corporation. If nobody was accepted into it in the last 6 months, the pilots they
  accepted.
- Their main is somewhere else, or they have no main: the pilots they accepted. If there are none in the last 6 months, the first
  corporation they lead.

When both lists are empty, the corporation opens. A list they pick is always shown, also when it is empty. The rule is `_opens_on`
in `get_recruits.py`.
If the page can't load the list it opens on, it tries again with the first corporation they lead, which the picker then shows.

## Which pilots

Accepted applications whose `updated_at` is in the last 180 days, one row for each pilot: their newest. Accepting is the last save
the site makes on an application, so `updated_at` is when it was accepted. An application accepted because the pilot joined in game
has the time they joined ([`joined.py`](../../backend/applications/joined.py)). Saving an accepted application in Django admin moves it.

Not listed: pilots who joined in game without an application, and pilots whose account was deleted.

**Pilot** is their main. Without one, or before its name is saved, `character_name` is null and the page says "Unknown character", as
Active and Records do.

**Recruited by** is the main of whoever pressed Accept (`processed_by`). It is "Not recorded" when the pilot joined in game before
anyone did, when that account was deleted, or when it has no main or the main has no saved name yet.

## Status

The first that fits. "The corporation" is the one that accepted them; "ours" is FL33T and BUILD.

| Status | When |
| --- | --- |
| `moved` | Their main is in another corporation of ours, and wasn't there yet when they applied |
| `on_leave` | They are in the corporation, and on leave |
| `trial` | They are in it, and on trial. The day is the one on the Trial tab, from the hourly alliance review; until the review has them, the days since they joined |
| `member` | They are in it otherwise. Since the later of joining and coming off trial |
| `left` | They were in it after they applied, and aren't now |
| `not_in_game` | None of these |

- Being in the corporation means their main is, or another character that joined after they applied. An alt that was already there
  doesn't count.
- Coming off trial is the day they were made active, also straight from leave they took on trial. A trial cleared because they left
  the alliance doesn't count.
- BUILD's corporations have no trial, so their pilots are members since they joined.
- Join history can take a day or more to arrive. Until then "member since" is the day they were accepted, and someone who joined and
  left again still reads "not in game yet".
- A pilot who joined and then deleted that character in EVE reads "not in game yet" too: deleted characters aren't counted.

## Message

Message opens the pilot's Discord profile in a new tab, after the site's usual notice about leaving the website. The site sends
nothing. There is no button for a pilot who left or has no Discord account: `discord_id` is null.

## Code

- `GET /api/applications/recruits`, with an optional `corporation_id`, or `mine=true` for the pilots the caller accepted: `backend/applications/endpoints/get_recruits.py`. The rows
  and the status rule are in `backend/applications/recruits.py`.
- The page is `frontend/app/src/pages/alliance/corporations/applications/recruits.astro`. Its table,
  `frontend/app/src/components/blocks/recruits/RecruitsTable.astro`, is loaded again by
  `frontend/app/src/pages/partials/recruits_component.astro` when another list is picked (`corporation_id=mine` is their own).
