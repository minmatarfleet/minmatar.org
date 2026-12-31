# Market seeding

What to bring to a staging market, who is already bringing it, and what sold ([#3886](https://github.com/minmatarfleet/minmatar.org/issues/3886)).
The design is in [design/market-seeding/](design/market-seeding/README.md). Code: `backend/market/helpers/seeding/`,
`backend/market/endpoints/seeding/` (`/api/market/seeding/...`), `backend/market/models/seeding_order.py`.

## The pages

`/market/ops/` (Market orders), `/market/ops/contracts/` (Contracts) and `/market/ops/report/` (Market Report). The address
stays `/market/ops/` because it is linked from Discord and the monthly reports; `ops_redirect_path` sends the older ones on.
Components are in `frontend/app/src/components/blocks/market_seeding/`, with the texts and rules in `src/helpers/seeding.ts`.

| Parameter | What it does |
| --- | --- |
| `view=advanced` | Every item with filters and exact numbers. Basic is the default |
| `item=<type id>` | With Advanced: finds the item, also one no fit uses, and opens it. The report links here |
| `market=deployment` | The deployment. The switch only shows while there is one, to pilots who may know where |

What is ticked lives in the browser until the order is saved. A pilot who already has an order gets the new picks added to
it. Signed-out visitors see the items and the report, without the ticks and the orders. An order that uses alliance freight links to
`/market/freight/calculator/?m3=&collateral=`, which fills the calculator in.

## Who sees contracts

Contracts are for Alliance and Associate pilots, also on leave (`market.contracts.view`, checked by
`market/helpers/contract_access.py`). Everyone else has no Contracts tab. The page and the API answer 403, and a
signed-out visitor to the page is asked to sign in. The older contract endpoints (`/market/contracts`,
`/market/contracts/metrics`, `/market/restock/contracts`) follow the same rule. Other community pilots, such as Militia,
can still bring items: an order or a quote with a fit on it answers 403, and other pilots' orders leave their fits out.
The Market card on `/market/` counts ships only for pilots who see contracts.

## Which market

The switch names the two systems, our staging and the deployment ("Amamake", "Assah"). The names come from the locations
set as staging and deployment, so when either one moves the pages follow without a code change.

`market=staging`, the default, is the location with `staging_active`. `market=deployment` is the location with
`deployment_active`: it answers 404 until that location is also `market_active` (tracked), which "Add a hub" on
`/market/ops/hubs/` turns on. Only a viewer who may know where we are deployed (`structures/stagings.py`: the alliance
and the campaign's members) gets it. For everyone else it is a 404 and the switch isn't there. The caches hold no
viewer's answer, only the market's. `market=staging` never falls back to the deployment.

The other market endpoints that need no sign-in answer only for markets a signed-out visitor may be told about, and for
the home staging (`market/helpers/public_markets.py`, on `structures/stagings.py`'s rule).

A structure's order book needs a character that can dock there. An NPC station has no order book of its own, so
`fetch_station_orders` takes its orders out of the region's public ones; when a page fails, the last book stays.

## How many to keep

Each tracked fit or item has a `quantity` (`EveMarketContractExpectation`, `EveMarketItemExpectation`), set on
`/market/ops/hubs/`. Home asks for 1 of each, which means "have some". A deployment asks for amounts: a fit is missing
while fewer are on contract, an item is to bring while fewer units are listed, whatever its sales, and the row says "12 of
45 in stock". A contract named after a fit (its name or an alias) counts whatever is in it; when under 80% of the fit's hull
and modules are inside, the fit's row warns "13 differ from the fit: 57% to 72% match". Only a contract whose name is no
fit's goes by its contents, and it needs that 80%. Sales go by name too: the hourly read
gives sold contracts the fit their title names (`name_finished_contracts`), so an alias added later counts past sales.
Items asked for that no fit uses are listed too. The suggested amount stays a day of sales. Readiness and market health
still only check that there is at least one.

## The numbers (`advice.py`)

| Number | Rule |
| --- | --- |
| Items listed | Every item our fits use at this market, and every item asked for by itself. `?item=<type id>` adds any other type |
| 30 day volume, markup | Inferred sales, and what buyers paid over the 30-day Forge average |
| Days of supply | Stock here at the pace of the last 30 days |
| Bring | One day of sales, rounded down to 1, 2, 5, 10, 25, 50, 100, 250, 500 or 1,000 |
| Chance to sell | Weeks of the last 12 whose sales cover the stock plus yours: 11 is High, 8 is Medium. Fits: 13 or 3 sold in 90 days |
| Sell at | The cheapest here (for a fit with none up, its usual price), at most 20% over Jita |
| You make | After 3.37% sales tax (items only: alliance contracts pay none) and freight. The broker's fee isn't counted |
| On the Basic list (`to_bring`) | Fewer listed than the amount set, or under 7 days of supply, a Jita price, and a Medium or High chance |
| Loses ISK | Sell at, after sales tax, is no more than the Jita price |

A fit with a part that has no Jita price has no Jita price either ("Not known"), so its order has no total.

Freight is the alliance's own route from the price baseline (Jita) to the market, split over as many contracts as its
limits need. Without a route, only hauling it yourself is offered.

## Seeding orders

`MarketSeedingOrder` holds items and fits a pilot will bring. It isn't a `FittingBuyOrder`, which is one pilot's shopping
workflow for fits and has no market and no end. A pilot has one order on its way per market. Saving again replaces its
lines and restarts its 3 days. It ends when the owner marks it listed or cancels it, or lapses at `expires_at`: nothing
has to run for that. Community members see every order, with only the owner's main character and the amounts. The ISK is
sent to the owner alone.

Orders don't close by themselves when the stock shows up in `EveMarketAttributedOrder`: that only covers pilots who
shared market access.

## The live report (`report.py`)

The last 30 full EVE days, from the same inferred sales as the monthly reports. A sale is only seen when the order book
sync gets through, so a day with fewer than 75% of the usual number of syncs is marked `missing_data`.

## Caches

`market:seeding_items`, `market:seeding_fits` and `market:seeding_report` are kept for an hour, all
`CachedRollup.get_or_compute` ([architecture/cached-aggregates.md](architecture/cached-aggregates.md)). Bump the version in
the key when a row's shape changes.

The items read 12 weeks of sales, which takes seconds, and `/market/` stops waiting for its count after 1.5. So
`refresh_market_seeding` (`refresh.py`) rebuilds the items and fits of every tracked market every 5 minutes, and a visitor
only builds them when the cache is empty. The hour covers the daily item history (12:15 UTC), which holds up the market
queue for about 30 minutes: refreshes are skipped then, and the last lists stay.
