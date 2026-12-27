# Campaign timer API

A party outside the alliance (an ally or a third party listed under a campaign's **Sides**) can send structure timers straight into that campaign's Timers tab from its own tools, and read every timer on it. The token uses the campaign's slug (`/api/campaigns/<slug>/...`), not its public key. A campaign manager gives them a token; every timer they send says who sent it.

Code: `backend/campaigns/services/timer_tokens.py` (tokens, rate limits), `backend/campaigns/endpoints/post_timer.py` (sending a timer), `get_timers.py` (reading the board), `backend/campaigns/endpoints/get_timer_tokens.py`, `post_timer_token.py` and `delete_timer_token.py` (Settings). Issue #3573.

## For campaign managers

Settings → Connections → **Timer API** (shown while the campaign's Timers feature is on).

- **Create token**: pick an ally or third party (never an enemy) and an optional label such as "Their timer bot". The token is shown **once**, with the address to send timers to. Copy it and send it to them privately. Only its SHA-256 is stored, so a lost token can't be shown again: revoke it and create another.
- A token also **reads** the campaign's whole Timers board (every timer, the alliance's own included). On an undisclosed campaign it reads only while the managers share **Timers** with coordinators (Settings → Coordinators).
- **Revoke** stops the token at once, for sending and reading. Timers it already sent stay on the board, still marked as theirs.
- Removing the party from **Sides**, or adding it again as an enemy, also stops its tokens.
- Each row shows the token's first characters (`mtt_ab12cd34…`), how many timers it sent and when it was last used, so a leaked token can be found and revoked.
- Only campaign managers (`_can_manage`) list, create and revoke tokens.

Their timers show "Sent by <party>" on the Timers tab, and the intel post on Discord has a **Sent by** line.

## For the party sending timers

```
POST https://api.minmatar.org/api/campaigns/<campaign-slug>/timers
Authorization: Bearer mtt_...
Content-Type: application/json

{
  "structure_name": "Kamela - Big Box",
  "system_name": "Kamela",
  "type": "fortizar",
  "state": "armor",
  "timer": "2026-12-20T18:30:00Z",
  "corporation_name": "Owner Corp",
  "alliance_name": "Owner Alliance",
  "fitting": null
}
```

- `timer` is when the structure comes out, in EVE time (UTC). A time without an offset is read as UTC.
- `type`: `astrahus`, `fortizar`, `keepstar`, `raitaru`, `azbel`, `sotiyo`, `athanor`, `tatara`, `tenebrex_cyno_jammer`, `pharolux_cyno_beacon`, `ansiblex_jump_gate`, `orbital_skyhook`, `metenox_moon_drill`, `player_owned_customs_office`, `player_owned_starbase`, `mercenary_den`.
- `state`: `anchoring`, `armor`, `hull`, `unanchoring`.
- `alliance_name` and `fitting` are optional.
- A skyhook, customs office or mercenary den is named with its planet, as the Selected Item window shows it: `"structure_name": "Orbital Skyhook (4B-NQN VII)"`, `"system_name": "4B-NQN"`. Without the planet, two skyhooks in one system read as the same structure.

| Answer | Meaning |
|---|---|
| `200` | Added. The body has the timer's `id` and `submitted_by`. |
| `400` | Not a timer we can add: an unknown solar system, a time more than an hour in the past, a blank corporation. `detail` says which. |
| `401` | No token, a wrong token, a revoked token, or the party was removed from the campaign. |
| `403` | The token is for another campaign, or the campaign isn't taking timers (finished, archived, a draft, or its Timers tab is off). |
| `409` | Already on the board: the same structure in the same system, coming out within 15 minutes of a timer that hasn't passed. `timer_id` is set when that timer is on this campaign. |
| `422` | The body doesn't match the fields above (e.g. an unknown `type`). |
| `429` | Over the limit: 30 requests an hour per token, accepted or not (a bucket of 30 that refills one every 2 minutes). Try again later. |

### Reading the board

The same token reads every timer on its campaign's board: active ones first (out now, soonest to repair first), then upcoming ones soonest first, then finished ones newest first, including the timers other parties and the alliance added.

```
GET https://api.minmatar.org/api/campaigns/<campaign-slug>/timers
Authorization: Bearer mtt_...
```

Each row has `id`, `name`, `structure_type`, `type_name`, `type_id` (null when unknown), `system`, `state`, `at` (EVE time), `repair_ends` (when the structure has repaired; the timer is active from `at` until then), `repair_known` (false when how long it stays open is our guess, so don't count down to it), `stage`, `final`, `alliance_id` (null when unknown), `alliance_ticker`, `corporation_id` (null when unknown), `corporation_name`, `ours` (one of Minmatar Fleet's own structures), `done` (true once it has repaired), `outcome` and `submitted_by` (the party that sent it; empty for the alliance's own).

| Answer | Meaning |
|---|---|
| `200` | The board. |
| `401` | A wrong or revoked token, or the party was removed from the campaign or made an enemy. |
| `403` | The token is for another campaign, the campaign isn't taking timers, or it is undisclosed and its managers don't share timers with other parties. |
| `429` | Over 120 reads an hour per token. Reads have their own allowance: polling the board never uses up the 30 an hour for sending timers. |

Both endpoints are in the API's OpenAPI document (`post_campaign_timer`, `get_campaign_timers`).
