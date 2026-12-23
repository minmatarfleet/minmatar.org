# Bringing a corporation into Associates

A CEO brings their corporation into Minmatar Fleet Associates from `/alliance/corporations/associates/bring/` (the "Bring your corporation" button on the Associates page). The site checks what it can, shows the two steps that only the EVE client can do, and opens the BUILD help ticket already written (#3791). Screens: `docs/design/bring-your-corporation/`. Pilots joining one of our own corporations use corporation applications instead.

## What the site checks

`backend/applications/associate_checks.py`, read from ESI each time the CEO opens the page or presses "Check again":

| Check | Source |
| --- | --- |
| Which corporations they are CEO of | One affiliation call for all their characters, then one public call per corporation outside our alliances |
| Another alliance | The corporation's public page; its name from the alliance's |
| Upwell structures and customs offices | The CEO's own token. When it can't list them (no Director token, a scope missing) the CEO is asked instead: a third step, "Own no structures" |

ESI has no route for alliance applications or the structure-transfer setting, so the CEO says they did both and the ticket reads "says the CEO". `POST /associates` runs the checks again, so a page left open can't skip them.

## The request

`AssociateRequest` (`backend/applications/models.py`), one open request per corporation (`open_corporation_id` is unique):

| Status | Meaning | Next |
| --- | --- | --- |
| `waiting` | Staff have to accept the corporation in EVE | `accepted`, `fixing`, `withdrawn` |
| `fixing` | Staff sent it back with a reason: no application, structure transfers on, or their own words | `waiting` when the CEO presses "I've fixed it", `accepted`, `withdrawn` |
| `accepted` | Accepted in EVE; it joins 24 hours later | |
| `withdrawn` | The CEO withdrew it, or it was closed | |

Every change goes through `act()` in `backend/applications/associates.py`, from the website, the Discord buttons and the hourly sweep alike.

## Who accepts

The people the BUILD help category names (Settings, Help tickets): its assignees, and the chiefs when it has a tribe group. They are mentioned in the ticket and each gets an `accept_associate` task ([Tasks](../tasks/README.md)); the first to press "Accepted in EVE" closes it for all of them. Anyone with the `help_tickets.manage` feature can press the buttons too. With no active BUILD category, new requests are refused.

The task and the ticket open the same choice: "Accepted in EVE", or what the CEO needs to fix. The site can't press Accept in EVE.

## The ticket

`backend/applications/associate_tickets.py` opens a normal help ticket (`HelpTicket`, a private thread in #help), so staff find it where the others are. Celery tasks do every Discord call: `open_associate_ticket_task`, then `update_associate_ticket_task` for each step. The page looks for the thread every 2 seconds, 10 times, then says Discord is slow. Accepting or withdrawing closes the ticket. A CEO who isn't on our Discord can't be added to the thread; the page still shows them every step.

`sweep_associate_requests_task` runs hourly:

- a corporation that is already in Associates is accepted (staff accepted it in EVE and pressed nothing);
- a request whose ticket was closed in Discord is withdrawn;
- a request the CEO has had to fix for 14 days is withdrawn;
- a ticket Discord refused to open is tried again.

## API

Under `/api/applications/associates`: `GET` (corporations and their requests), `GET /{corporation_id}/checks`, `POST` (start), `GET /requests/{id}`, `POST /requests/{id}/action` (`fixed` and `withdraw` for the CEO; `accept` and `send_back` for staff) and `POST /requests/{id}/discord-action` (the bot's buttons, service account only).

## Tests

`backend/applications/test_associates.py`, `bot/tests/test_associates.py`, `frontend/app/testing/pages/partials/associate_components.test.ts`, `frontend/app/testing/e2e/specs/associates.e2e.mjs`.
