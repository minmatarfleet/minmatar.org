# Build planner: profit and locations

`/industry/planner/` answers "is this worth building, and where?" before a pilot plans anything (#3783). The approved screens are in `docs/design/build-planner/`. Two parts of them are built: the start page, and profit by location. "Plan it" opens the step-by-step planner (`/industry/orders/planner/`) at the picked location with the same parts built.

## How the profit is worked out

`backend/industry/helpers/build_profit.py`, once per [planner facility](planner-facilities.md) that can make the item:

| Part | Source |
|---|---|
| Price | Lowest sell order at the market we restock (`market.helpers.restock.restock_location`), else its average sale in the last 28 days, less 5% (`SELLING_FEES_PERCENT`: sales tax and broker fees). Reactions, and items nobody trades there, sell in Jita. |
| What is built | Only the parts that are cheaper to build there than to buy delivered (`_best_plan`). It drops the parts that lose money and plans again, at most four times. |
| Materials | Jita sell. Minerals are bought as compressed ore where a refinery refines it, at the best refining skills; if an ore has no price, the minerals are bought. |
| Blueprint | The site's defaults (`default_blueprint_me_te_percent`), the cheapest invention for T2 and T3, and the LP and ISK of the copies for navy hulls. |
| Freight | The route from Jita, else what the freight calculator charges for whole trips. An item that sells in Jita also pays for the way back. Moving a finished item from another system to the staging market is not counted. |
| Sells in | The batch over the last four weeks of sales at the market. |

Things without a price count as free and are named under the table (`unpriced`). A location that can't make the item, or has no cost index yet, is left out. Without a quantity the batch is ten runs (one for capital ships, a hundred for reactions).

Results are cached for five minutes per item and quantity (`PROFIT`, a [`CachedRollup`](../architecture/cached-aggregates.md)). One answer costs dozens of plans, so it runs under `stored_data()` (`backend/industry/helpers/stored_data.py`): it calls neither ESI nor the SDE host, and reads each recipe, price and ore yield once. Something we hold no recipe for is bought, or answers 404 when it is the item itself.

## API

| Endpoint | What |
|---|---|
| `GET /api/industry/planner/profit/{type_id}?quantity=` | Profit at every location, best first. 404 when nothing makes the item. |
| `GET /api/industry/planner/ideas` | Up to three ships to start from |
| `POST /api/industry/planner/plans` with `exclude_strictly: true` | Buys every excluded part, even when something under it is built for another part. "Plan it" sends it, so both pages count the same parts. |

The ideas are the ships that sold for the most in the last four weeks, kept when they earn something and everything has a price, ordered by profit each times units sold. `refresh_build_ideas_task` works them out every hour (`build_ideas.py`); the page only reads the cache.

## Page

- `src/pages/industry/planner/index.astro`: `?type_id=`, `&quantity=` and `&location=`. Without an item it shows the search and the ideas.
- `src/pages/partials/build_profit_component.astro` answers a change of amount or location with the table, and the header out of band.
- Blocks in `src/components/blocks/build_planner/`, helpers in `src/helpers/build_profit.ts`.
- A profit is green from 20% of the sale, yellow from 10%, orange below that and red for a loss (`profit_tone`).

## Not built yet

From the same design: Build or buy, Invention, Settings, several items at once and "too many to sell"; refining and better batch sizes; saved plans with their steps; and using your own stock, blueprints and skills.
