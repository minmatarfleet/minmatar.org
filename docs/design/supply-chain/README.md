# Supply chain pages: what changes, and what they build on

Status: approved design, not built yet ([#4053](https://github.com/minmatarfleet/minmatar.org/issues/4053)). The screens are the images in this folder. The pilots and all
figures in them are made up, so don't use them to check a build.

A pilot comes here to see how much ISK each product moves in a usual month, and how, and decides from that what to build, sell or mine.

## What is wrong today

The list has names and no figures, and stretches a blueprint picture under each name. The product page opens on a verdict that sets
losses against builds, and a lost ship isn't always one that someone would buy. Many "Imported" items are built by us.

## Structure

| Tab | How it moves | Types |
| --- | --- | --- |
| Ships | Market, Contracts, Orders | Frigate, Destroyer, Cruiser, Battlecruiser, Battleship, Capital |
| Components | Market, Contracts, Builds (used by our own builds) | Capital part, Core part, Reaction, Fuel block, Rig |
| Materials | Market, Buyback (ore counts as its minerals) | Mineral, Ice, Planetary |

- **The list** has four columns: name, ISK a month, units a month, how it moves. The headers sort, and it opens on the most ISK.
- **Picking a way** ranks by that way alone and dims the rest of each bar. The control is also the color key.
- **20 rows**, and more load on scroll under a header that stays. Bars stand in for the rows that are loading.
- **A product** is one page: ISK moved with each of 13 weeks, Made from, Used in, Who builds it, For sale. A material has Where to mine it.
- **Needed now**, with Claim, is on top when an order is open.
- **Buttons:** Plan a build (red) and Order (grey). A material has Sell to buyback (red).
- **Signed out:** names and what a product is made from. The server leaves the figures out.
- **How we count** is behind the `?` on the title: a month's average over 90 days, and one line for each way.
- **Cut:** the Build tab, "Built in-house", volume, hangar stock, coming in and going out, and where ships died. Losses are a link to zKillboard.

## What changed while designing it

| Round | One row showed | Why it changed |
| --- | --- | --- |
| 1 | Built of lost | A loss doesn't mean someone would buy or fly another |
| 2 | For sale of sold, in groups such as "Running out" | Pilots should see what moves and judge for themselves |
| 3 | ISK moved a month, and how | Kept. Then clearer colors, better columns, filters, scrolling and amounts that are easier to read |

## Style

It follows the List and One thing layouts in [page-layouts](../page-layouts/README.md).

| Element | Desktop | Phone |
| --- | --- | --- |
| Row | 60 high: 40 picture, name, 112 ISK, 128 units, 380 bar, 16 arrow, 24 apart | Picture, name and ISK, with the bar under them |
| Bar | 12 high, 2 between parts | The same |
| Filters | The way on the left, then type and search on the right | Search and a Filters drawer, which also sorts |
| Product page | Main column and a 320 side column, 32 apart | One column. The buttons are in the bottom bar |
| Weekly chart | 200 high, an amount on every bar | An amount on the highest bar only |

- **Colors:** `#3f7ff0` for market, `#cc9000` for contracts and buyback, `#d1569f` for orders and builds. They pass a color blindness check
  on `#1a1a1a`. They aren't tokens yet.
- **Amounts:** one decimal for billions, a small gap, then the letter in a lighter weight and `--fleet-yellow`: 79.5 B.

## What the site has to build on, and what it lacks

- `industry/helpers/product_insights.py` already gathers builders, orders, sales and losses for each product by week, in a cached rollup.
  Its sales count units, so ISK has to be added.
- `EveMarketInferredSale` has market sales, worked out from changes to sell orders, so they can be low. `EveMarketContract` has contracts,
  `IndustryOrderItemAssignment` deliveries, and `BuybackLedgerEntry` buyback.
- `ProductsList`, `ProductInsightsPanel`, `ProductWeeklyChart`, `DataTable` (sorts), `SeedingFilters` with its phone drawer, a segmented
  `ChipGroup` and `HtmxPager` cover most of the screens.
- **One delivery, two records:** an order handed over by contract is in both sources. `IndustryContractAssociation` rarely matches a finished
  market contract, so it needs a real match. The drawings left out contracts with five or more of one hull.
- **Contract prices** include the fit. A contract with several hulls needs a rule for splitting the price.
- **Used in builds** isn't stored. Finished jobs times blueprint amounts gives it, without material savings. Reactions show no jobs.
- **Refining yields** are missing for most compressed ores.
- **Order prices** (`target_unit_price`) can be empty. The market price stands in.
