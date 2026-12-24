# Your application on a corporation's page

A corporation's page and its apply page show the signed-in pilot their own application (#3815). Both read
`GET /api/applications/corporations/{corporation_id}/mine` (`backend/applications/viewer.py`).

| `state` | When | The page says |
| --- | --- | --- |
| `none` | Nothing sent, or the decision is old news | Nothing, or the answers kept in this browser |
| `open` | A pending application to this corporation | Where it is, its recruiters and the Discord chat. `reminded_at` is the last stall nudge to these recruiters |
| `open_elsewhere` | A pending application to another corporation | Which one, and "Move it here" when `can_move` |
| `accepted` | Accepted in the last 7 days, and no character is in the corporation yet | How to join in EVE |
| `rejected` | Denied in the last 14 days | Up to three other corporations. Never why ([rejection reasons](rejection-reasons.md)) |

A pending application wins over any decision, because a pilot can have only one open at a time. `sent_at` is when it
reached these recruiters: after a move, that is the time of the move, and older nudges don't count as reminders.

The apply page is for pilots who can still apply. One with an open application goes to the corporation's page, and so does
everyone else when the corporation isn't recruiting. The corporation's own members see the requirements as an applicant does,
without a way to send anything.

## Moving it

`POST /api/applications/me/move` moves the caller's own pending application, with the same answers. It is refused
when the corporation isn't taking applications, when the pilot doesn't meet one of its required rules, or when the
application moved in the last hour (each move pings recruiters). After it, the same things happen as when a recruiter
transfers one: `transferred_at` restarts the [stall nudges](stall-nudges.md), the Discord thread is renamed and the
new recruiters are pinged, and they get the applicant's history alert.

## Suggestions after a no

Alliance corporations that are recruiting and whose required rules the pilot meets, largest first with trial
corporations last. Corporations that ever said no to this pilot, or that one of their characters is in, are left out.

## Turning applications off

The CEO and directors open or close their corporation under **Settings › Recruiting › Applications**
(`corporation_takes_applications_component`, `PUT /api/eveonline/corporations/corporations/{id}/takes_applications`). It is
`EveCorporation.recruitment_active`, and each change is in Admin's change log. While it is off:

- the API refuses new applications and moves to it, its page says "Not taking applications" and has no apply button;
- the quiz, the suggestions after a no and the Academy's Graduation tab leave it out;
- its Reddit post stays in the rotation until it is paused under Settings › Reddit;
- applications already open stay with its recruiters, and its members and roles keep syncing.
