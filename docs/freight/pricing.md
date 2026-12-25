# Freight pricing

Freight quotes any served system or station to any other (**freeform**),
priced from what the haul costs. **Standard routes** (`is_core` routes in
code, "core routes" in older text) are chief-set prices on busy lanes. On a
standard route's lane the customer pays the cheaper of the two.

The calculator is laid out as a checkout: Route, Cargo, Add-ons, Discount
code, then a summary whose lines (Fuel, Cyno cost, Gate cost, Cargo size,
Collateral, Express, and the discount) match the groups on the Freeform pricing settings page. Gate cost
shows only on a freeform haul into a hub. The add-ons are cards with no
checkbox: the whole card lights up when it is picked.

Code: `backend/freight/helpers/freeform.py` (quotes, paths, PushX),
`backend/freight/helpers/pricing.py` (core route price),
`backend/freight/helpers/system_bank.py` (banks and ESI sync).

## Services

| Service | Who | Price |
|---|---|---|
| **Standard** | Everyone: outsiders and alliance members' personal hauls | The cheaper of the lane's standard route (per m³, any amount) and the freeform price (a full load: fuel, cynos, gates **plus hauler pay**) |
| **Alliance logistics** (`service: corporation`) | The CEO of a corporation on the list (Settings › Add-ons, `FreightServiceCorporation`), issuing a corporation contract | The cheaper of the lane's standard route at its **alliance logistics price** (`alliance_isk_per_m3`, else the standard price) and freeform **at cost**: a full load of fuel, cynos and gates, no hauler pay |

Core routes are the busy lanes: a hauler can stack contracts, so they charge
per m³ with a minimum fee and should be the cheaper option. Freeform lanes see
little traffic, so a freeform contract pays for the whole trip whatever its
volume.

A core route's minimum fee is a floor under the volume price: below
`min_fee / isk_per_m3` m³ (60M at 450 ISK/m³ is 133,334 m³) every cargo costs
the same. The quote returns it as `breakdown.min_fee` (ISK, 0 for none). Under
it, a gold box joined to checkout's Volume field says "Paying the 133,334 m³
minimum" and how much more fits for the same fee (`freight_minimum`, never
past one full load; collateral is still charged on top), and "Your haul" shows
"Minimum fee, 133,334 m³" in place of "Cargo size". The row's tooltip has the
rate, the fee and the threshold.

Seeded with Rattini Tribe and Minmatar Fleet Holdings (when the database knows
them). Alliance logistics is for CEOs: a pilot can pick it only when one of
their characters is the CEO (`EveCorporation.ceo`) of a listed corporation.
A CEO of one listed corporation gets one Alliance logistics card; a CEO of
several gets a card per corporation ("Alliance logistics: Rattini Tribe"),
and ticking one unticks the others.

**Express** (anyone): adds `express_fee_millions` (150M) to the reward and
sets the contract windows to `express_expiration_days` /
`express_days_to_complete` (1 / 1), so a late contract expires instead of
paying the bonus. On an Express quote the "Cheaper than" rows add the
competitors' rush fees to their prices (`pushx_express_millions`, 200M: PushX's
flat rush fee, read from pushx.net/rates.php 2026-12-01, with no time
guarantee; `blackfrog_express_millions`, 0 until a chief sets it: Black Frog's
site doesn't publish one).

**Urgent** (Fleet Commanders, `pulse.fleet-commanders`, on any haul): no
extra cost. The Discord post pings the Freighters role, as an Express one does.

### Contract tags

The calculator's "Get contract instructions" puts `EXPRESS` and/or `URGENT`
in the contract's description. The contract sync reads them back
(`freight/helpers/contract_kind.py`) to colour each contract by kind
(standard, corporation, express, urgent) in the contract list and in its
Discord post. A description is free text, so a word alone isn't enough:

- **Urgent** only when the issuing character's pilot may mark a haul Urgent
  (an active Fleet Commander). Then the post is the red "Urgent courier
  contract" and pings the Freighters role. From anyone else the word is
  ignored.
- **Express** when the [reward check](#reward-check) found the reward
  reaches the Express quote (`FreightContractCheck.express`), with or
  without the word: the price alone says so, and Express wins over
  alliance logistics. Otherwise when the description says EXPRESS and the
  reward covers `express_fee_millions`, less any discount code the
  contract's reward check honoured. The post is "Express courier contract"
  and pings the Freighters role.

On a shadow route these two still ping, without the contract's details;
other contracts there aren't posted.

A [discount code](#discount-codes) goes in the same description.

### Reward check

After each contract sync, `freight/helpers/reward_check.py` quotes every
contract issued in the last 2 hours that has no check yet, with the
calculator's own pricing, with and without Express from one path search
(`freeform.standard_and_express_quotes`): its start and end, volume and
collateral, a [discount code](#discount-codes) as it
stood when the contract was issued, and alliance logistics when it was
issued for a listed corporation. It quotes as `ALL_ROUTES`, which sees
every location and standard route (shadow ones too), because the issuer is
often not a site user. A reward within 1% of the Express quote, or above
it, is Express by its price (`express`); that contract, and one tagged
`EXPRESS` (even when the reward doesn't cover the fee, so it shows
Underpaid), is compared with the Express quote, and any other with the
standard one. A standard contract paid a little over stays standard; one
overpaid by the Express fee or more is Express and pings the Freighters,
whatever its own windows say: the price alone decides (owner's call). The
check runs before the Discord posts, so a contract's first post already
knows. The quote is stored once in `FreightContractCheck`
(`expected_reward`, `kind` core/freeform, `express`, or an `error_code` such as
`no_path` or `too_large`); later price or settings changes never re-judge
it, and older contracts are never backfilled.

`GET /api/freight/contracts` and `/contracts/history` compare the reward
with the stored quote on read (`reward_check`, `expected_reward`): within
1% is `correct`, below is `underpaid`, above is `above`, and no quote is
`unchecked`. Only the people who see every contract (the Freighters group,
`freight.manage` holders and superusers, `can_view_all_contracts`) get it, and
the server also leaves the money and the haul details out for everyone else:

| Field | Everyone who can't see every contract |
| --- | --- |
| `reward`, `collateral` | `null` in both lists |
| `reward_check`, `expected_reward` | `null` in both lists |
| start, end, completion and sync time of a finished contract | `null` in the history |
| `kind` of a finished contract | `standard` in the history (Express would give the reward away) |

The history is public, so a visitor sees who created a contract, its size,
its status and who delivered it, and nothing about its worth or its route.
Requesters keep the start and end of their own open contracts. The website
opens a contract's row to these details only when the response has them.

The history comes a page at a time (`limit`, 50 by default and at most 100,
and `offset`), with the `total`. `q` searches every contract, not just the
page: a contract matches when its row shows the search as typed or, when none
does, every word of it (date created, creator,
who delivered it, size, and the route for those who see it). Searching never
finds a contract by something the viewer can't see. The CSV keeps giving every
contract at once (`backend/freight/helpers/contracts_history.py`).

### Issuer names

Many issuers have no character on the site. Every freight contract sync
(`eveonline.tasks.corporations.sync_freight_contracts`, every 5 minutes,
the length of ESI's cache on corporation contracts)
runs `freight/helpers/issuer_names.py`, which stores the issuer's EVE name
in `EveCorporationContract.issuer_name`: from our character table when we
have it, otherwise from ESI `POST /universe/names/` (public, one call per
1,000 distinct issuers). It names every freight contract still without
one, so the first run filled the contracts synced before names were stored;
after that a run with nothing new makes no ESI call. It checks the error
budget before every call and stops at the first error other than a 404.
One id ESI doesn't know fails a whole call with a 404, so that batch is
split in half, depth first, until the id is alone; it is stored as `""` and
never asked again. A run spends at most 25 404s (`MAX_NOT_FOUND_PER_RUN`),
enough to isolate at least one id, and the next sync goes on.

`GET /api/freight/contracts` returns it as `issuer_name` and never calls
ESI. The website keeps the pilot badge for issuers on the site
(`issuer_character_name`); for anyone else it shows `issuer_name` linking
to their EVE Who page, and "Unknown pilot" until the next sync names them.

## Discount codes

Freight managers (`freight.manage`) make them in Settings › Discount codes: a
code (4 to 20 letters and numbers; never `EXPRESS` or `URGENT`, never
reused), a percentage (1 to 100), a last day (EVE time, inclusive) and a
scope: every haul, freeform included, or chosen one-way standard routes
(matched by their start and end stations).

- **The code, percentage and routes are fixed.** Only on/off and the last day
  change, each logged with who and when (`FreightDiscountCodeEvent`, plus an
  audit entry). Codes are never deleted.
- **The discount comes off the final reward**, after collateral and the
  Express fee. It is applied after the standard-route-or-freeform choice.
- **A code that can't be used leaves the price alone** and the quote says why
  (`discount.error`: `unknown`, `disabled`, `expired`, `wrong_route`,
  `alliance`, `rate_limited`). Alliance logistics is at cost, so codes never
  apply to it.
- **Rate limits**, per client address and per user too when signed in. A quote
  takes 10 new codes at once, then one a minute; a code already tried costs
  nothing again for an hour, so recalculating is free. Over the limit the haul
  is priced without the code (`rate_limited`). The quote log takes 10 posts at
  once, then one every 10 seconds, then answers 429. The website passes the
  visitor's address on in `X-Forwarded-For`
  (`frontend/app/src/helpers/forwarded_for.ts`), counting proxies as
  `app/client_ip.py` does (`TRUSTED_PROXY_COUNT`, `EDGE_PROXY_HOPS`): set both
  the same for `app` and `frontend`. Limits:
  `backend/freight/helpers/discount_rate_limit.py`.
- **The contract carries it.** The instructions put the code in the
  description. The reward check reads it back, judges it as the code stood at
  the contract's issue time (switching it off later changes nothing), and
  stores the code, percentage and ISK on `FreightContractCheck`. A code the
  contract couldn't use is still linked, with 0 taken off, so the contract
  shows Underpaid and is listed under the code.
- **Usage.** A *quote* is a pilot opening the contract instructions with the
  code applied (`POST /api/freight/discount-quotes`, once an hour per same
  haul; signed-out pilots are recorded without a name). *Contracts* are the
  checks linked to the code, so contracts older than the reward check's
  2-hour window are never counted. *Discount given* sums delivered ones.

Code: `backend/freight/helpers/discounts.py`; editor endpoints
`backend/freight/endpoints/manage/` (`*discount_code*`).

## Quote

`GET /api/freight/quote?origin_location_id=&destination_location_id=&m3=&collateral=&corporation_id=&express=&urgent=&discount_code=`

`GET /api/freight/quote-options` tells the calculator which alliance
logistics corporations the pilot runs, whether they may mark a haul Urgent,
and the Express fee and windows.

`GET /api/freight/standard-routes?origin_system_id=&destination_system_id=`
lists the live standard routes leaving the From system (`group: from`) and
reaching the To system (`group: into`), for the "Choose a standard route"
suggestion.

`GET /api/freight/popular-routes` lists the calculator's "Popular routes": the
system pairs with the most finished contracts in the last 90 days, busiest first
(at most four), each with the stations most of that pair's contracts used. One
click fills in both ends. Nobody keeps a list: the row follows what gets hauled.
A route counts only when both ends are `freight_active` locations in a delivery
system and not an NPC station of a blocked model, so a click always gives a
quote. Contracts at an end of a shadow route never count, for anyone, so the
row can't give a shadow route away.

1. Both ends resolve to an `EveLocation` (structures and stations we know)
   or an NPC `eveuniverse.EveStation`.
2. Freeform needs both systems in the delivery bank, and neither end may
   be an NPC station of a blocked model (`kind: freeform`).
3. When an active, visible **standard** route (`is_core`) joins those
   exact locations, it is priced too (`kind: core`; alliance logistics at
   its alliance price and collateral rule), and the quote is whichever
   reward is lower. If only one of them can quote, that one is used.
4. The quote carries `pushx_estimate`, `blackfrog_estimate` and
   `show_savings` for the "Cheaper than" rows, and `isotope_price`,
   `fuel_per_ly` and `return_ly` for the Fuel line's breakdown.

Failures return 400 with a `code`: `unknown_location`, `same_system`,
`system_not_served`, `station_blocked`, `too_large`, `collateral_over_cap`,
`no_path`, `not_service_corporation`, `urgent_not_allowed`.

The website turns `too_large` into a quote at the lane's maximum: it asks for
the maximum (a quote with `m3=0`), quotes that, rewrites the Volume field to
it and says so under the field ("Capped at one full load: 350,000 m³."). The
API itself still refuses the larger volume.

## Freeform formula

All inputs are `FreightPricingSettings` (Settings › Freeform pricing, Add-ons, and Collateral & savings).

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
  neither, it is 730 ISK. A quote never calls ESI. The fallback, or a price
  older than three days, logs a warning (Sentry logs, at most once an hour)
  without changing the price.
- The way back skips legs into or out of highsec: an empty freighter can't
  jump into a hub.

### Path

Dijkstra over active bank systems that have coordinates. Two systems are
linked when at most `jump_range_ly` apart; a leg costs its fuel plus one
cyno. A highsec system (security 0.45 and up) is only ever a start point.
Arriving at a highsec hub means jumping to the hub's `gate_exit_system_id`
and taking `gate_jumps` highsec gates, each charged `highsec_gate_fee`. The
gate exit prefers a system with an alliance structure (see Sync).

### Collateral

The calculator needs a collateral above 0: an empty or 0 box shows no price and
keeps "Get contract instructions" off, and `/market/freight/contract` refuses
it. The quote API itself still prices 0 (the freight settings preview and the
route editor quote at 0).

| Service | Rate | Limit |
|---|---|---|
| Standard, freeform | `standard_collateral_modifier` (1%) on all of it; on a path through highsec gates at least `highsec_collateral_modifier` | `standard_max_collateral` (10B) |
| Standard, standard route | the route's `collateral_modifier` | the route's own `max_collateral`, set per route by freight managers (rate and fixed routes); empty: none |
| Corporation (alliance logistics) | free up to `corporation_free_collateral` (5B), then `corporation_collateral_modifier` (0.5%) on the part above | none, on any lane |

On a lane with a standard route, a haul over one option's limit is quoted by
the other: over the route's maximum it is freeform (when under 10B), over 10B
it is the route (when it has no maximum, or a higher one).

## Standard routes

Freighter Pricing 2.0 (migration 0024, set once; chiefs change them on the
site after) priced the rate routes by the jumps the freighter makes:

| Jumps | Per m³ | Collateral | Minimum |
|---|---|---|---|
| 1 | 300 ISK | 1% | 40M |
| 2 | 400 ISK | 1% | 60M |
| 3 | 500 ISK | 1% | 80M |

and alliance logistics at 0 ISK/m³, so it pays the minimum plus its own
collateral rule (free to 5B, 0.5% above). Routes with more jumps, fixed-fee
routes and routes whose ends aren't in the bank kept their prices. The same
migration set freeform to 10M per cyno, 10M per highsec gate, 100M hauler pay
and 1% collateral.

Rate routes charge
`max(min_fee_millions, isk_per_m3 × m3) + collateral_modifier × collateral`;
alliance logistics pays `alliance_isk_per_m3` (when set) per m³ and its own
collateral rule. Fixed-fee routes price as before. Every route has an
optional collateral maximum (`max_collateral`, "Max collateral" in the
editor, both modes) for standard service; empty means no limit. Before
checkout, rate routes ignored it, so migration 0022 cleared values left on
rate routes. `GET /api/freight/routes` returns it as `max_collateral` and
`/routes/{id}/cost` rejects a collateral over it.

Prices are set by freight managers in Admin › Freight › Routes. A lane is
one row with its price each way, and opens the editor for both. Adding a route
can add its return (`add_return`). Each route carries `freeform_full_load`, the freeform price of
a full load on its systems: above `freeform_full_load / isk_per_m3` m³ the
freeform price is cheaper and the list flags the lane. The editor previews a
sample haul against freeform.

Removing a route made in error (`DELETE /api/freight/manage/routes/{id}`): only
a retired route, and only when no freight contract runs on its lane (start and
end location) and no discount code names it; otherwise the API answers 409 and
the editor says to keep it retired. Removing is logged.

## Service settings and change log

`FreightSettings` (one row, Settings › Service settings, `freight.manage`
holders only; `GET|PATCH /api/freight/manage/settings`) holds the freight
corporation id (default `FREIGHT_CORPORATION_ID`, 98705678, which stays the
fallback while there is no row; **only a superuser may change it**: a chief's
PATCH that changes it is a 403, sending the current value back is fine, and
`can_edit_corporation` in the response tells the form to show it read-only), the default max volume, max collateral and
contract times that a new route starts with (a route created without those
fields takes them; the Add route form is pre-filled), and the quote disclaimer
(plain text, 1,000 characters at most). `freight_corporation_id()` reads the
corporation id (cached five minutes, cleared on save); the `FreightContract`
manager filters on it in SQL. The disclaimer reaches the calculator as
`quote_disclaimer` on `GET /api/freight/quote-options` (additive).

`FreightChangeLog` records every route add, remove and field change and every
service or freeform pricing setting change: who, when, field, before and after
(Settings › Change log; `GET /api/freight/manage/changelog`, paged, chiefs only).
Rows are written beside the site audit entry, whose summary never carries the
disclaimer text.

## Supported systems

`FreightSystem` rows (Settings › Supported systems; pilots see the list as
"View supported systems"). Seeded with the
Amarr/Minmatar warzone (`feed.FeedMonitoredSystem`, `fw_warzone`), the hubs
Jita, Hek and Rens, the hub gate exits (Ignoitton, Otou), and the cyno
midpoints and freight ends outside the warzone (Olettiers, Basgerin, Assah).
Chiefs paste names to add systems and remove them. Removing a midpoint can
make lanes longer or unquotable.

## Kickout stations

`FreightBlockedStationType` (Settings › Kickout stations). NPC stations of an
active model are listed last in the picker, greyed with a Kickout tag that
explains why, and are refused by freeform quotes. Structures are never blocked. Seeded with the seven kickout models.

The picker's other places come in this order, and the first is the default:
our known locations (any `EveLocation` in the system the viewer may see, not
only freight ones, so a market hub like Jita IV - Moon 4 counts), then the stations and structures with
the most courier contracts starting or ending there (non-shadow contracts,
counted per system and cached for six hours), then by name. A busy system
lists five (plus the picked one), then "Choose from N more", which also
reveals the kickout stations. Structures we track show their hull
render (from `EveStructure.type_id`); others get a pin.

## Savings vs PushX and Black Frog

Settings › Collateral & savings. `show_savings` turns the rows off.

`pushx_estimate`: `pushx_base_millions` (200M) + `pushx_per_system_millions`
(100M) per lowsec/nullsec system on the path (start and destination
included), plus collateral: free to 5B, +50M to 10B, +150M to 15B, +100M per
further 5B, at most +850M.

`blackfrog_estimate`: Black Frog's JF price (red-frog.org's quote API, read
2026-11-30) by straight-line distance and collateral: one jump (10 LY or
less) 250M / 325M / 450M up to 1B / 4B / 10B, two jumps (20 LY or less)
375M / 450M / 575M (`blackfrog_{1,2}jump_{1b,4b,10b}_millions`). None for
longer trips, over 10B collateral, or loads over `blackfrog_max_m3`
(340,000 m³).
`freight.tests_freeform.PushxGuardTests` fails if a freeform hub lane at the
seeded settings is less than 30% under it (a test guard, not a setting).

## Sync

```bash
pipenv run python manage.py sync_freight_systems
```

Fills missing coordinates, security and regions through eveuniverse/ESI,
finds each hub's gate exit (adding it to the bank),
loads NPC stations for bank systems, and resolves blocked models'
`type_id`s. Celery runs it daily at 12:20 EVE time, an hour after downtime
(`freight.tasks.sync_freight_systems`). Each step runs only while its data is
missing (a hub's gate exit, a system's stations, loaded once even when there
are none), so a settled bank makes no ESI calls; the run stops at the first
failure or when the ESI error budget is low. A paste adds at most 100 systems.

A hub's gate exit is the lowsec system nearest it by gate, through highsec
only, unless a system with an alliance structure a freighter can dock at (a
large or extra large Upwell structure owned by a FL33T or BUILD corporation,
anchored and online, from the universe page's list) is at most
`PREFERRED_EXTRA_GATES` (3) gates further: then that one, so Jita's haulers
land at Olettiers rather than Ignoitton. A hub whose exit has no alliance
structure is searched again on every run, so a new structure near a hub
moves its exit; stargates are stored after the first search, so later
searches make no ESI calls.

## Industry planner

`industry.helpers.freight_costs.estimate_freight_cost` uses the core route
from the price-baseline hub into the facility. With no route, freight costs
nothing (`has_route` false): the planner never prices a freeform trip.
