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
| `market=staging` | The deployment staging. The switch only shows while there is one |

What is ticked lives in the browser until the order is saved. A pilot who already has an order gets the new picks added to
it. Signed-out visitors see the lists, without the ticks and the orders. An order that uses alliance freight links to
`/market/freight/calculator/?m3=&collateral=`, which fills the calculator in.

## Which market

`market=home` is the home staging. `market=staging` is the location with `deployment_active`: it answers 404 until that
location is also `market_active` (tracked). No seeding endpoint names the deployment
(`location_name` is empty), because the page is public, and `market=home` never falls back to it.

The other market endpoints that need no sign-in answer only for markets a signed-out visitor may be told about, and for
the home staging (`market/helpers/public_markets.py`, on `structures/stagings.py`'s rule).

## The numbers (`advice.py`)

| Number | Rule |
| --- | --- |
| Items listed | Every item our fits use at this market. `?item=<type id>` adds any other type |
| 30 day volume, markup | Inferred sales, and what buyers paid over the 30-day Forge average |
| Days of supply | Stock here at the pace of the last 30 days |
| Bring | One day of sales, rounded down to 1, 2, 5, 10, 25, 50, 100, 250, 500 or 1,000 |
| Chance to sell | Weeks of the last 12 whose sales cover the stock plus yours: 11 is High, 8 is Medium. Fits: 13 or 3 sold in 90 days |
| Sell at | The cheapest here (for a fit with none up, its usual price), at most 20% over Jita |
| You make | After 3.37% sales tax (items only: alliance contracts pay none) and freight. The broker's fee isn't counted |
| On the Basic list (`to_bring`) | Under 7 days of supply, a Jita price, and a Medium or High chance |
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

`market:seeding_items` and `market:seeding_fits` for 5 minutes, `market:seeding_report` for an hour, all
`CachedRollup.get_or_compute` ([architecture/cached-aggregates.md](architecture/cached-aggregates.md)). Bump the version in
the key when a row's shape changes.
