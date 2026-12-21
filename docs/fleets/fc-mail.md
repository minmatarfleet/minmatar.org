# FC mail

An FC mails the pilots of their fleet in game, from one of their own characters. The site builds the recipient list and sends in the background; it never sends from the alliance's mail character.

Code: `backend/fleets/helpers/fleet_mail.py` (rules and sending), `backend/fleets/endpoints/fleet/get_fleet_mails.py`, `post_fleet_mail.py`, `post_fleet_mail_retry.py`, the task `fleets.tasks.send_fleet_mail_batch`, and the Mail section of the fleet's Settings tab (the gear; `?section=mail#settings`, old `#mail` links open the gear) (`frontend/app/src/components/blocks/FleetMail.astro`, partial `fleet_mail_component`).

## Who can mail

The pilot feature `fleets.mail` (gate `fleets.mail`, default for the Alliance affiliation) opens the Mail section and the endpoints. On top of it the user must be the fleet's FC (`created_by`), a superuser, or for a tribe group fleet a manager of its group. Strategic FCs and `fleets.delete` holders are **not** enough: a mail goes out under the sender's own name. Everything else is a 403.

The sender must be one of the user's own characters with `esi-mail.send_mail.v1`. The FC role's scopes did not change. When a character lacks the scope, the Mail section lists it with an "Add mail permission" button that opens the existing add-character flow (`/api/eveonline/characters/add?token_type=Executor&character_id=...`) and returns to the Mail section. The Executor set also carries Director, Market and the executor mail read scopes (`EXECUTOR_SCOPES` in `backend/eveonline/scopes.py`), which is what the character is asked for.

## Rules

| Rule | Where |
| --- | --- |
| Subject at most 1,000 characters, body at most 10,000 (ESI's limits), checked by the request schema and again after the fleet details are added | `fleet_mail_schemas.py`, `compose_body` |
| At most 3 mails per fleet, counted under a row lock on the fleet | `create_mail` |
| Recipients: everyone seen in the fleet (default), signed up (ship or role), by role (filled or volunteered), signed up but never in the fleet | `recipient_ids` |
| Recipients are deduplicated by character id; the sender's own character is left out | `recipient_ids`, `create_mail` |
| One ESI mail per batch of at most 50 character recipients | `split_batches` |
| "Add the fleet's details" appends the EVE start time, doctrine name, the AAR forum and the SRP page. Built on the server from the fleet; the request carries only a flag | `fleet_details_text` |
| `approved_cost` is always 0 | `esi_mail_body` |

## Sending

`post_fleet_mail` records an `EveFleetMail` and one `EveFleetMailBatch` per 50 recipients, then queues `fleets.tasks.send_fleet_mail_batch` per batch, 10 seconds apart (`BATCH_SPACING_SECONDS`). The task runs on the `fleets` queue (routed by its name). ESI's `char-social` group allows 600 tokens per 15 minutes per character; a send costs 2 and a refusal 5, so the spacing stays well inside it. `esi_budget` tracks the group (`GROUP_LIMITS`) and holds the bucket after a 429; a held bucket, or an app-wide error budget under its floor (`can_spend`: a CSPA split sends many refused mails, each counting toward ESI's 100 errors a minute), defers the batch without using an attempt.

A batch that fails with a rate limit (420, 429), a 5xx, a transport error or ESI's mail spam refusal (520, `MailStopSpamming`) goes to `retrying` and is tried again after 60, 300 and 900 seconds (300, 900 and 1,800 for the spam refusal): at most 3 retries, then `failed`. Any other refusal fails at once. Statuses: `queued`, `sent`, `retrying`, `failed`.

ESI refuses a whole mail when any recipient charges for mail (CSPA) and `approved_cost` is 0. The batch is then halved (the other half becomes a new batch) until the refused pilot stands alone; that batch fails with `refused_ids` set and the Mail section lists the pilot by name. A charge refusal is never retried; "Retry failed" requeues the other failed batches with a fresh set of attempts.

## What is kept and logged

The mail row keeps the sender user and character, subject, body (needed for a retry), recipient filter and count, and time. The log line has the sender, recipient count and subject; never the body. The API does not return the body.

## API

| Method and path | Purpose |
| --- | --- |
| `GET /api/fleets/{id}/mails` | Senders and whether each can send, recipient counts per choice, mails left, and every mail with its batches' status |
| `POST /api/fleets/{id}/mails` | Create and queue a mail (201) |
| `POST /api/fleets/{id}/mails/{mail_id}/retry` | Requeue the failed batches |

None is used by the desktop app. Tests: `backend/fleets/test_fleet_mail.py`.
