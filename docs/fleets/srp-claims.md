# SRP claims

A pilot who lost a ship on a fleet submits the killmail from that fleet's page or from `/ships/srp/` (issue #3788, designs in [../design/fleet-srp/](../design/fleet-srp/)). Paying stays a decision the SRP team makes by hand: nothing here approves a claim.

## What a pilot sees

- **The finished fleet** shows their losses on its Overview: "You lost a Guardian. This ship is available for reimbursement. Expires in 7 days." with Submit killmail beside the title (in the bottom bar on phones). Once one is submitted it lists what became of each.
- **The dialog** (`/partials/srp_claim_component/`) asks which ship when there are several, or takes a zKillboard or EVE link. The form shows whether they were in the fleet when it died and how the fit differs from the fleet's. "What happened?" is required; a combat log is optional.
- **`/ships/srp/`** is one page with tabs (issue #3862, designs in [../design/ship-reimbursement/](../design/ship-reimbursement/)):
  - **Overview** has a card for each fleet role SRP pays for: its ships, about what share of a fitted one SRP covers, and the ISK approved and rejected in 90 days or all time.
  - **Your losses** (`/ships/srp/losses/`) starts with what SRP paid the pilot beside the average pilot, then lists the losses they can still submit from any fleet, claims the SRP team has and claims rejected in the last 30 days. A paid claim shows on its fleet.
  - **Queue** (`/ships/srp/queue/`, before December 2026 `/ships/srp/killmails/`, which redirects) lists the claims still waiting, where one is withdrawn.
  - **SRP amounts** (`/ships/srp/programs/`), the gear, is for SRP managers: what each ship pays and its fleet role. When an amount changes, the claims still waiting at the old one are listed, to pay at the new amount or keep as submitted. An approved claim is never on that list: its amount is what the pilot was paid (issue #4221). Each amount changed this way is kept with the old one and who changed it (`ReimbursementAmountChange`, shown on the claim in the Django admin).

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

The fleet's SRP tab lists its claims, waiting ones first with their total. A claim opens with the checks, what the pilot wrote, the killmail and combat log, and buttons to copy the pilot's name and the amount for the payment. The SRP team (`srp.process`) approves or rejects; the FC who created the fleet can only reject. Rejecting needs a reason of at least 10 characters, which goes in the pilot's mail and beside the loss. When EVE's spam limit blocks that mail (many decisions in a row), it is sent again over the next hour and a half (`backend/srp/tasks.py`). A rejected claim can still be approved, unless the pilot submitted the loss again: then only the new claim can (`backend/srp/endpoints/requests/patch_request.py`), so one ship is never paid twice.

Who approved a claim is kept (`approved_by`), and so is who sent the ISK (`paid_by`, `paid_at`): **Mark as paid** on the claim, before or after approving, and **Not paid** to take it back (`PATCH /api/srp/v2/requests/{id}/paid`, issue #4222). Only the SRP team sees the names; the FC and the pilot see the day. Approving, rejecting or paying what somebody already did is refused with their name ("Already approved by Ayla Ren"), and the pilot gets no second mail. A paid claim can't be rejected or withdrawn, and its amount no longer follows SRP amounts. Claims approved before January 2027 have no approver and may well be paid, so they say to check the wallet first.

The Queue tab of `/ships/srp/` keeps the team's queue of every fleet.

## The numbers on the page

- **Fleet role** (`ShipReimbursementProgram.fleet_role`, `backend/srp/fleet_roles.py`) decides a ship's card. Left empty, it follows the ship's class: logistics are Remote Repair, force recons Cynos, battleships Damage. SRP managers change it under SRP amounts.
- **The share covered** (`backend/srp/coverage.py`) is what SRP pays divided by what the ship is worth, to the nearest 5 and at most 100, without insurance. A ship's worth is the average zKillboard value of the alliance's losses of it in 180 days (the latest 200 at most). Under 3 losses it is the Jita price of our newest fit of that ship, and with no priced fit the average of the losses there are. A card shows the average of its ships' shares. `srp.tasks.refresh_srp_coverage` looks every hour for ships that are new or a week old; a ship with no known value shows no share, and one we learn nothing new about keeps its last value.
- **Approved and rejected ISK** (`GET /api/srp/stats/roles`) count claims by when they were submitted. Claims on ships SRP no longer lists are on no card. A loss that was rejected, submitted again and approved counts as approved only, here and in the pilot's totals.
- **The pilot's totals** (`GET /api/srp/stats/mine`) count every character on the account. The average is over pilots with an approved or rejected claim in the period, and is left out with fewer than 5, when it would say what one of them was paid. A pilot with no claims sees 0 beside the average.
