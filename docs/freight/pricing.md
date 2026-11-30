# Freight pricing

Freight quotes any served system or station to any other (**freeform**),
priced from what the haul costs. **Core routes** are chief-set prices on
busy lanes. On a core lane the customer pays the cheaper of the two.

Code: `backend/freight/helpers/freeform.py` (quotes, paths, PushX),
`backend/freight/helpers/pricing.py` (core route price),
`backend/freight/helpers/system_bank.py` (banks and ESI sync).

## Quote

`GET /api/freight/quote?origin_location_id=&destination_location_id=&m3=&collateral=`

1. Both ends resolve to an `EveLocation` (structures and stations we know)
   or an NPC `eveuniverse.EveStation`.
2. Freeform needs both systems in the delivery bank, and neither end may
   be an NPC station of a blocked model (`kind: freeform`).
3. When an active, visible **core** route (`is_core`) joins those exact
   locations, it is priced too (`kind: core`), and the quote is whichever
   reward is lower. If only one of them can quote, that one is used.

Failures return 400 with a `code`: `unknown_location`, `same_system`,
`system_not_served`, `station_blocked`, `too_large`, `collateral_over_cap`,
`no_path`.

Alliance customers are users whose main is in `FL33T_MEMBER_ALLIANCE_IDS`
(Minmatar Fleet Alliance and Associates). Everyone else pays the public rate.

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
               + hauler_pay
isk_per_m3     = ceil(trip_cost / capacity_m3)
reward         = max(min_fee, isk_per_m3 × m3) + collateral_fee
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

| Customer | Core route | Freeform | Max collateral |
|---|---|---|---|
| Alliance | free up to `alliance_core_free_collateral` (5B), then `alliance_core_collateral_modifier` (0.5%) on the part above | `alliance_freeform_collateral_modifier` (0.5%) | `alliance_max_collateral` (none) |
| Public | the route's `collateral_modifier` | `public_collateral_modifier` (1%) | `public_max_collateral` (10B) |

A route can override the alliance free amount and modifier
(`alliance_free_collateral`, `alliance_collateral_modifier`). On a freeform
path through highsec gates, the rate is at least
`highsec_collateral_modifier`.

## Core routes

Rate routes charge `max(min_fee_millions, ISK/m³ × m3) + collateral fee`,
with `alliance_isk_per_m3` (empty = `isk_per_m3`) for alliance customers.
Fixed-fee routes price as before. `GET /api/freight/routes` and
`/routes/{id}/cost` are unchanged and always public-priced.

Migration `0021_seed_core_routes` seeds Fritz's list in both directions
(Jita ↔ Amamake, Auner, Resbroko, Basgerin, Huola; Amamake ↔ Auner, Amo,
Resbroko, Huola, Basgerin; Huola ↔ Assah as an alliance-only shadow route),
skipping any lane whose locations don't exist.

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
`freight.tests_freeform.PushxGuardTests` fails if a seeded core route or a
hub lane is less than `pushx_target_discount` (30%) under it.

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
from the price-baseline hub into the facility, else the alliance freeform
price from the hub's system (`route_label` "Freeform").
