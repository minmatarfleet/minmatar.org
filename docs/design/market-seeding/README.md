# Market seeding: what changed, and how it is built up

Status: built ([#3886](https://github.com/minmatarfleet/minmatar.org/issues/3886); how it works is in [../../market-seeding.md](../../market-seeding.md)). The screens are the images in this folder. Sizes are measured on the boards,
in pixels: use the nearest token, not the number. The pilots, sellers, stock, sales and orders are made up.

Market ops becomes **Market seeding**. Pilots pick what they will bring to a market and make an order that everyone can see. Basic
gives the answer, and Advanced has every item with filters and exact numbers. It replaces the design in `docs/design/market-ops/`.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Columns in the list | Up to ten, with the amount to bring | 30 day volume (ISK), 30 day markup, days of supply | "Death by columns": the rest belongs in the opened row |
| Amount to bring | A column, the same for everyone | Set in the order, filled in and editable | It only matters once an item is picked |
| How much we suggest | About a slow week of sales | One day of sales, rounded down to a plain amount | Advice that costs ISK errs very low |
| Who brings what | Nothing | Seeding orders, seen by everyone for 3 days | Ten pilots with the same advice bring the same item |
| Will it sell | Nothing | Chance to sell: High, Medium or Low | A profit means little if the item sits there |
| Getting it there | Alliance freight only | Alliance freight, or haul it yourself | A small order loses ISK to the minimum fee |
| Contracts | Picture cards | The same rows as Market orders | One layout for the same job |
| Sales | A tab of its own | A live Market Report with the monthly reports under it | One place for what sold, now and before |
| Explaining a column | A `?` beside the title | A dotted underline with a tooltip | It is how the site does it everywhere else |

## Structure

**Header.** Tabs Market orders, Contracts and Market Report. On the right, two switches: Amamake or the staging, and Basic or
Advanced. The Market Report and the staging's empty pages have no Basic or Advanced.

**Basic.** One line of text, the list, "Show 2 more that lose ISK", then the seeding orders. Your own order moves above the list and
opens. Ticking an item brings up a bar with the count, Clear and Set amounts.

**Your seeding order.** A dialog with one row for each item (chance to sell, bring, sell at, you make), how it gets there, what it
costs in Jita and what you make. An order that loses ISK says "You lose" and what hauling it yourself would make.

**Opened row.** Basic: the market now, sales each week, and the fits it is used on. Advanced adds sales over 3, 7, 30 and 90 days and
the orders on sale here. Contracts: what sold, this fit, and the sellers.

**Loading.** The Market Report shows its boxes and headings at once, with bars where the numbers will be, so nothing jumps when they
arrive (`loading.webp`, `loading-phone.webp`). `SeedingReportSkeleton` copies the sizes of `SeedingReport`: change both together.
Only the line about missing data moves the rest down, because the page can't know about it yet.

**Phone.** The same parts in a different structure:

| Desktop | Phone |
| --- | --- |
| Three columns | Volume on the right, markup and days under the name, named once in the heading |
| Market Report tab | "Report" |
| Filters in a row above the list | One Filters button that opens a sheet |
| Tick boxes in Advanced | "Add to your order" in the opened row |
| Opened row in three columns | One column, and the fits become a link |
| Count, Clear and Set amounts in the bar | One full width button, "Set amounts for 5 items" |

## Style

| Element | Desktop |
| --- | --- |
| Row height | 54 to 60, heading 48 |
| Inside a row | 20 at the sides |
| Tabs to content | 32, and 24 on a phone |
| Between the list and the orders | 32 |
| Page edge on a phone | 16 |

- Basic rounds its numbers (150, 890K). Advanced shows them in full (4,401 and 894,000).
- The arrow that opens a row is at the right edge, as on the site's other expanding tables.
- Set amounts, Create seeding order and Mark as listed are the only red buttons, one on each screen.
- A day with missing data is hatched, with one line that says so.

## The numbers

- **Bring:** one day of sales, rounded down to 1, 2, 5, 10, 25, 50, 100, 250, 500 or 1,000.
- **Chance to sell:** how many of the last 12 weeks sold more than the stock here plus yours. High is 11 or more, Medium is 8 or
  more. Fits use sales in 90 days: High is 13 or more, Medium is 3 or more. It ignores price and orders on their way.
- **Sell at:** the cheapest here, never more than 20% over Jita.
- **Markup and volume:** inferred sales against the average price in The Forge.
- **You make:** after sales tax and freight. The broker's fee isn't counted.

## What the site has to build on, and what it lacks

- **Sales:** `EveMarketInferredSale`. It depends on how often the order book is checked, so it is low on days when checks failed.
- **Orders:** no seeding order yet. `FittingBuyOrder` holds fits to buy and overlaps with it.
- **Closing an order:** `EveMarketAttributedOrder` knows the orders of pilots who shared market access, so theirs could close alone.
- **Tabs:** `SectionTabs`. **Monthly reports:** `/amamake-market/`.
- **Freight:** the calculator only accepts `?to=`, so it can't be filled in from an order yet.
- **The staging:** its market isn't tracked, so its three tabs are empty pages.
