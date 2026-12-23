# SRP claims

A pilot who lost a ship on a fleet submits the killmail from that fleet's page or from `/ships/srp/` (issue #3788, designs in [../design/fleet-srp/](../design/fleet-srp/)). Paying stays a decision the SRP team makes by hand: nothing here approves a claim.

## What a pilot sees

- **The finished fleet** shows their losses above the tabs: "You lost a Guardian. This ship is available for reimbursement. Expires in 7 days." with Submit killmail (in the bottom bar on phones). Once one is submitted it lists what became of each.
- **The dialog** (`/partials/srp_claim_component/`) asks which ship when there are several, or takes a zKillboard or EVE link. The form shows whether they were in the fleet when it died and how the fit differs from the fleet's. "What happened?" is required; a combat log is optional.
- **`/ships/srp/`** lists the losses they can still submit from any fleet, claims the SRP team has, claims rejected in the last 30 days, the three rules and what each ship pays. "View killmails" lists the claims still waiting, where one is withdrawn. A paid claim shows on its fleet.

## Rules

| Rule | Where |
| --- | --- |
| A claim is submitted within 7 days of the loss (decided by BearThatCares, 2026-12-22) | `backend/srp/claim_window.py` |
| A claim belongs to a fleet; the pilot, or another character on the account, was tracked in it when the ship died | `is_valid_for_reimbursement` in `backend/srp/helpers.py` |
| The ship has an SRP amount above zero, set at the time of the claim | `ShipReimbursementProgramAmount` |
| What happened is written down | `backend/srp/endpoints/requests/post_request.py` |
| A killmail with a claim waiting or paid can't be claimed again; one that was withdrawn or rejected can, with its link | `duplicate_kill` in `backend/srp/endpoints/requests/helpers.py` |

## Where the data comes from

- **Losses**: the kills recorded for the fleet, or our killmail feed while the fleet is fresh (`backend/srp/losses.py`). A loss the feed missed is claimed with its link. `GET /api/fleets/{id}/my-srp` lists one fleet's, `GET /api/srp/losses` every fleet of the last 7 days.
- **A killmail link**: read from the feed when it has it, else from ESI. A zKillboard link has no hash, which ESI needs, so the hash comes from the feed or from the pilot's own synced killmails (between them, every claim of November and December 2026). Without either the pilot is asked for the ESI link; zKillboard's API is never asked from a request ([external-limits.md](../architecture/external-limits.md)).
- **The fit check** (`backend/srp/fit_check.py`) compares module names on the killmail, without charges, with the closest fit the fleet asked for: its composition and accepted refits. It is saved on the claim (`fit_check`), so the SRP team sees what the pilot saw even if the fleet's fits change. No fits on the fleet means no check. It informs people; it never refuses a claim.

## What the SRP team sees

The fleet's SRP tab lists its claims, waiting ones first with their total. A claim opens with the checks, what the pilot wrote, the killmail and combat log, and buttons to copy the pilot's name and the amount for the payment. The SRP team (`srp.process`) approves or rejects; the FC who created the fleet can only reject. Rejecting needs a reason of at least 10 characters, which goes in the pilot's mail and beside the loss. When EVE's spam limit blocks that mail (many decisions in a row), it is sent again over the next hour and a half (`backend/srp/tasks.py`). A rejected claim can still be approved, unless the pilot submitted the loss again: then only the new claim can (`backend/srp/endpoints/requests/patch_request.py`), so one ship is never paid twice. `/ships/srp/` keeps the team's queue of every fleet.
