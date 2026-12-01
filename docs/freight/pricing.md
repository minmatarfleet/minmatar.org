# Freight pricing

Freight quotes any served system or station to any other (**freeform**),
priced from what the haul costs. **Core routes** are chief-set prices on
busy lanes. On a core lane the customer pays the cheaper of the two.

Code: `backend/freight/helpers/freeform.py` (quotes, paths, PushX),
`backend/freight/helpers/pricing.py` (core route price),
`backend/freight/helpers/system_bank.py` (banks and ESI sync).

## Services

| Service | Who | Price |
|---|---|---|
| **Standard** | Everyone: outsiders and alliance members' personal hauls | The cheaper of the lane's core route (per m³, any amount) and the freeform price (a full load: fuel, cynos, gates **plus hauler pay**) |
| **Corporation** | Corporation contracts from a corporation on the service list (Manage › Corporation service, `FreightServiceCorporation`) | **At cost**: a full load of fuel, cynos and gates, no hauler pay |

Core routes are the busy lanes: a hauler can stack contracts, so they charge
per m³ with a minimum fee and should be the cheaper option. Freeform lanes see
little traffic, so a freeform contract pays for the whole trip whatever its
volume.

Seeded with Rattini Tribe and Minmatar Fleet Holdings (when the database knows
them). A pilot can pick corporation service only for a listed corporation they
have a character in.

**Express** (anyone): adds `express_fee_millions` (150M) to the reward and
sets the contract windows to `express_expiration_days` /
`express_days_to_complete` (1 / 1), so a late contract expires instead of
paying the bonus. PushX's rush, for comparison, is a flat +200M with no time
guarantee.

**Urgent** (freight managers and Fleet Commanders, corporation hauls only):
no extra cost. The Discord post pings the Freighters role.

### Contract tags

"Copy contract details" puts `EXPRESS` and/or `URGENT` in the contract's
description. The contract sync reads them back
(`freight/helpers/contract_kind.py`): the contract list colours each contract
by kind (standard, corporation, express, urgent), and a new Urgent contract
from a freight manager or Fleet Commander pings the Freighters role.

## Quote

`GET /api/freight/quote?origin_location_id=&destination_location_id=&m3=&collateral=&corporation_id=&express=&urgent=`

`GET /api/freight/quote-options` tells the calculator which service
corporations the pilot can pick, whether they may mark a haul Urgent, and the
Express fee and windows.

1. Both ends resolve to an `EveLocation` (structures and stations we know)
   or an NPC `eveuniverse.EveStation`.
2. Freeform needs both systems in the delivery bank, and neither end may
   be an NPC station of a blocked model (`kind: freeform`).
3. Standard service only: when an active, visible **core** route
   (`is_core`) joins those exact locations, it is priced too
   (`kind: core`), and the quote is whichever reward is lower. If only one
   of them can quote, that one is used.

Failures return 400 with a `code`: `unknown_location`, `same_system`,
`system_not_served`, `station_blocked`, `too_large`, `collateral_over_cap`,
`no_path`, `not_service_corporation`, `urgent_needs_corporation`,
`urgent_not_allowed`.

## Freeform formula

All inputs are `FreightPricingSettings` (Manage › Pricing).

```
fuel_per_ly    = base_fuel_per_ly × (1 − 0.1 × JFC) × (1 − 0.1 × JF)   # 3,600 at IV/IV
jump_range_ly  = 5 × (1 + 0.2 × JDC)                                     # 10 LY at V
isotope_price  = max Jita sell of Helium, Nitrogen, Oxygen, Hydrogen Isotopes
fuel(leg)      = leg_ly × fuel_per_ly × isotope_price

trip_cost      = fuel(path out)
               + fuel(path back)            if charge_return_leg
               + cynos × cyno_fee           # one per jump
               + highsec_gates × highsec_gate_fee
               + hauler_pay                 # standard service only
isk_per_m3     = ceil(trip_cost / capacity_m3)   # shown for comparison
reward         = trip_cost                  # a full load, whatever the m³
               + collateral_fee
               + express_fee                # Express only
```

- The isotope price comes from the stored Jita book
  (`market.helpers.pricing.baseline_book`), then Forge history. With
  neither, it is 730 ISK. A quote never calls ESI.
- The way back skips legs into or out of highsec: an empty freighter can't
  jump into a hub.

### Path

Dijkstra over active bank systems that have coordinates. Two systems are
linked when at most `jump_range_ly` apart; a leg costs its fuel plus one
cyno. A highsec system (security 0.45 and up) is only ever a start point.
Arriving at a highsec hub means jumping to the hub's `gate_exit_system_id`
and taking `gate_jumps` highsec gates, each charged `highsec_gate_fee`.

### Collateral

| Service | Rate | Limit |
|---|---|---|
| Standard | `standard_collateral_modifier` (1%) on all of it; on a freeform path through highsec gates at least `highsec_collateral_modifier` | `standard_max_collateral` (10B) |
| Corporation | free up to `corporation_free_collateral` (5B), then `corporation_collateral_modifier` (0.5%) on the part above | none |

## Core routes

Standard service only. Rate routes charge
`max(min_fee_millions, isk_per_m3 × m3) + collateral_modifier × collateral`;
fixed-fee routes price as before. `GET /api/freight/routes` and
`/routes/{id}/cost` are unchanged.

Core route prices are set by freight managers in Freight settings; the v2
migrations don't change any existing route's price. Keep a core lane's rate
below its freeform full-load rate (the quote shows both) so core stays the
cheaper, any-amount option; a haul is never charged more than a full load,
since standard service takes the cheaper of the two.

## Delivery system bank

`FreightSystem` rows (Manage › Delivery systems). Seeded with the
Amarr/Minmatar warzone (`feed.FeedMonitoredSystem`, `fw_warzone`), the hubs
Jita, Hek and Rens, the hub gate exits (Ignoitton, Otou), and the cyno
midpoints and freight ends outside the warzone (Olettiers, Basgerin, Assah).
Chiefs paste names to add systems and remove them. Removing a midpoint can
make lanes longer or unquotable.

## Blocked station models

`FreightBlockedStationType` (Manage › Blocked stations). NPC stations of an
active model show as unavailable in the picker and are refused by freeform
quotes. Structures are never blocked. Seeded with the seven kickout models.

## PushX check

`pushx_estimate`: 200M + 100M per lowsec/nullsec system on the path
(start and destination included), plus collateral: free to 5B, +50M to 10B,
+150M to 15B, +100M per further 5B, at most +850M. Quotes show the saving.
`freight.tests_freeform.PushxGuardTests` fails if a freeform hub lane is less
than `pushx_target_discount` (30%) under it.

## Sync

```bash
pipenv run python manage.py sync_freight_systems
```

Fills missing coordinates, security and regions through eveuniverse/ESI,
finds each hub's nearest lowsec system by gate (adding it to the bank),
loads NPC stations for bank systems, and resolves blocked models'
`type_id`s. Celery runs it daily (`freight.tasks.sync_freight_systems`).

## Industry planner

`industry.helpers.freight_costs.estimate_freight_cost` uses the core route
from the price-baseline hub into the facility, else the standard freeform
price from the hub's system (`route_label` "Freeform").
