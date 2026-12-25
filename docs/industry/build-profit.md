# Build planner: profit, locations and saved plans

`/industry/planner/` answers "is this worth building, and where?" before a pilot plans anything (#3783). The approved screens are in `docs/design/build-planner/`. Built so far: the start page, profit by location, what to build or buy, invention, the settings, several items at once, who refines the ore, batch sizes that waste less, saved plans with their steps, and the pilot's own stock, blueprints and skills. Signed in, "Plan it" saves a plan (below). Signed out it opens the step-by-step planner (`/industry/orders/planner/`) at the picked location with the same parts, copy, freight, ore, longest job, refining tax and refining character. It has one ME and TE for every blueprint, so there the pilot's own count for the parts too, and it has its own Jita prices, so "sell in" doesn't go along, nor does the material price setting. That planner takes one item, so with several "Plan it" lists them.

## How the profit is worked out

`backend/industry/helpers/build_profit.py`, once per [planner facility](planner-facilities.md) that can make the item:

| Part | Source |
|---|---|
| Price | Lowest sell order at the market we restock (`market.helpers.restock.restock_location`), else its average sale in the last 28 days, less fees. Reactions, and items nobody trades there, sell in Jita. A pilot can pick another market ("Where to sell", below). |
| What is built | Only the parts that are cheaper to build there than to buy delivered (`_best_plan`). It drops the parts that lose money and plans again, at most four times. |
| Materials | Jita sell. Minerals are bought as compressed ore where a refinery refines it, at the yield of whoever refines (below); if an ore has no price, the minerals are bought. What a pilot already has there costs nothing (below). |
| Blueprint | The ME and TE the pilot typed, else the pilot's own blueprint (below). Otherwise the site's defaults (`default_blueprint_me_te_percent`), the invention that earns most for T2 and T3, and the LP and ISK of the copies for navy hulls. |
| Freight | The route from Jita, else what the freight calculator charges for whole trips. An item that sells in Jita also pays for the way back. Nothing when the pilot hauls it (below). Moving a finished item from another system to the staging market is not counted. |
| Sells in | The batch over the last four weeks of sales at the market. The page shows it for our own market only: the sales it counts in Jita are not the ones a batch of ours competes with. |

Things without a price count as free and are named under the table (`unpriced`). A location that can't make the item, or has no cost index yet, is left out. Without a quantity the batch is ten runs (one for capital ships, a hundred for reactions).

Results are cached for five minutes per item, quantity, copy, forced part and setting (`PROFIT`, a [`CachedRollup`](../architecture/cached-aggregates.md)). One new item costs dozens of plans, so a caller gets 30 requests and 60 new items a minute (`NEW_ITEMS` in `post_profit.py`; cached items don't count), and it runs under `stored_data()` (`backend/industry/helpers/stored_data.py`): it calls neither ESI nor the SDE host, and reads each recipe, price and ore yield once. Something we hold no recipe for is bought, or answers 404 when it is the item itself.

### Build or buy

The planner builds a part when that is cheaper than buying it delivered. A pilot can force either way (`build`, `buy`): it counts for every item, and a part the plan no longer needs drops out of the list. `saving_isk` is what building saves over buying at the picked location.

### Invention

Decryptors are compared at the picked location with the real cost of the parts there, best profit first; one without a price is left out. The comparison is only worked out when asked for (`with_inventions`, the Invention tab) and has its own cache. "Use my copies" builds from the pilot's copies at their ME and TE and counts no invention.

### Where to sell, and who hauls

Three cards under the figures compare the markets for the picked location (`sell_markets.py`, `markets` in the answer), each with its price for one and the profit of the whole batch:

| Card | Price | Fees |
| --- | --- | --- |
| Amamake (`staging`) | As in the table above | 5% (`SELLING_FEES_PERCENT`: sales tax and broker fees) |
| Jita sell (`jita`) | Lowest sell order in Jita | 5% |
| Jita buy (`jita_buy`) | Highest buy order in Jita, today's: a large batch can sell through it | 3.37% (`BUY_ORDER_FEES_PERCENT`: sales tax only) |

Each card also counts its own freight. A card is off when nothing in the list has a price there. With several items, one that Amamake doesn't trade counts at its Jita price. `usual` marks the market used when a pilot picks nothing; its card sends an empty `sell_in`, so changing something else on the page never pins a market.

**Hauler** is "Alliance" (freight as above) or "Me", which counts no freight either way. Both choices are kept in the `build_settings` cookie and in a saved plan, and don't count in the number on "Settings".

### Your stock, blueprints and skills

Signed in, the planner counts with what the pilot has, all from our own tables:

- **Stock** (`own_stock.py`, `build_supplies.py`). Materials, finished parts, ore, datacores, decryptors and relics that lie in the location's system cost nothing, are not bought and pay no freight. A part that is all there is not built. Own ore is refined first and still pays the refining tax; ice and the ores the planner never buys (Arkonor, Bistot and the like) don't count. The item itself is never taken from stock, and several items don't use the same units twice. `stock_isk` is what the used stock costs in Jita.
- **Where stock comes from.** The [character sync](../architecture/character-sync.md) already reads every character's assets each four hours; it keeps the industry materials, and what open fitting orders need ([idle-assets.md](../idle-assets.md)), that lie loose in a hangar or container in a system we build in (`CharacterStock`). Not what is fitted, in a ship's hold or in asset safety, and not corporation assets. A pasted list (`PastedStock`) replaces all of that and counts at every location, until the pilot empties it.
- **Blueprints** (`own_blueprints.py`). The item is built from the pilot's best researched original, or from equal copies when they have enough for the batch, one job a copy (more when the longest job is set shorter than a copy's runs). An invented item then needs no invention, while a faction hull's copies still count their LP and ISK: the pilot paid for them and could sell them. For parts only originals count, because copies run out. Choosing "Invent" (`blueprint=invent`, `use_own: false`), a decryptor, or a typed ME or TE wins.
- **Skills.** The chance of an invention is that of the pilot's character who does it best; the best skills when none of them can. Who refines is below. Job times don't use skills, because the jobs are shared over characters.

Two saved plans can count the same stock.

### Who refines

The yield of the ore depends on who refines it (`refiners.py`), so the profit does too. In this order: the character picked on the Refining tab (`refiner`), the signed-in pilot's best refining character, and the best skills for everyone else. Only skills and implants we have from ESI count: a character without skill data is left out, and one without a known implant has none.

The Refining tab (`with_refiners`) compares the pilot's characters at the picked location, and up to ten members who can help, best yield first. A member is only listed after switching "Refine for others" on for a character (`RefiningHelper`), and only alliance members see the list or can ask. "Ask" sends the pilot's message as a Discord DM ([notification](../notifications/README.md) `industry.refining.asked`), at most ten an hour; the same words to the same character go once a day. The location's `refine_rate` is null, and the tab hidden, when nothing is refined.

The step-by-step planner gets the pilot's own character. For a helper it gets only their yield (`refine`).

### Batch sizes that waste less

A run of a part or reaction makes a fixed amount, so some batches leave a lot over. For one item, `compare_sizes` works out up to eight sizes above the pilot's, at most a quarter more and never over a month of sales. It suggests the one that earns the most each, when it wastes less, makes a profit and earns at least 2% more each. The table adds a smaller and a larger batch to compare. `wasted_isk` is what is left over of parts and reactions at the Jita price; blueprint copies with runs left are not counted.

The header shows one hint: the better size, or "Get help refining" when a helper adds at least 5% to the profit, whichever adds more ISK. It loads after the page (`build_improvements_component`), because it costs more plans.

### Settings

They count for everything a pilot plans, so the site keeps them in the `build_settings` cookie (`src/helpers/build_settings.ts`): where to sell and who hauls (picked on the page, not in the dialog), no compressed ore, the longest job, what materials cost next to Jita sell, the refining tax, and whether the pilot's stock counts. The blueprint's ME and TE are the item's own and stay in the page's address.

### Several items

`build_batch.py` takes one to ten items. Each is planned and cached on its own, then added up per location; only locations that can make all of them count. Freight is worked out once for everything together, so a minimum fee is paid once. Parts that two items share are not batched together. With an item that has no price the total profit is unknown.

A batch that takes over 30 days to sell shows orange, over 60 red. Over 60 the main button cuts each such item to a month of sales (`month_quantity`).

## Saved plans

"Plan it" saves the items, the location and every choice as a plan (`SavedBuildPlan`), and opens its steps at `/industry/planner/plans/<id>/`. Only the pilot sees it. A pilot has at most 20 unfinished plans (`MAX_PLANS`); finishing one takes it off the list, deleting it removes the row.

**The work is worked out once**, when the plan is saved (`build_work.py`), and stored in `work`: what to buy, ship, refine, invent, start and sell. Prices that move later change nothing a pilot already bought. Only the last step reads today's price, and its profit. "Update the plan" on the planner's other tabs, or its settings, works it out again and keeps the pilot at the same step.

**Steps**, in order; one with nothing to do is left out:

| Step | What it shows |
|---|---|
| Buy | Everything from Jita, as Multibuy takes it, and beside it what comes from the pilot's stock as it was when the plan was saved. The copies of a faction hull are named beside it. |
| Ship | Volume, collateral and reward of the freight contract. None with "I haul it" or when nothing is bought, and no contract where the alliance doesn't deliver. |
| Refine | The ore, and who refines. Picking someone else never changes the ore that was bought: a lower yield says which minerals are short. When another member refines, it shows the ore to send and the minerals that come back, by name and yield only. |
| Invent, React, Build | The jobs, shared over the pilot's characters by free slots (`job_slots.py`). Reactions and builds come in rounds, what a round needs before it. |
| Ship back | For what sells in Jita. |
| Sell | Price, and what is left after fees. |

**When jobs are ready.** ESI shows a pilot's and their corporation's jobs only every few hours, so both ways count. Once ESI shows every job of the step running, their real end times show. Before that, "I've started them" estimates the end from how many jobs each character can run at once (their slot skills). A job counts for one plan only (`job_ids`): the one that waited longest. Nothing moves on by itself: the pilot always goes to the next step. `follow_build_plans_task` looks every ten minutes, from our own tables only, and sends one Discord message a step when its jobs are ready ([notification](../notifications/README.md) `industry.plan.ready`); each plan has a switch for it. Jobs the pilot already collected are no news, and a plan at the same step for 90 days isn't watched any more.

## API

| Endpoint | What |
|---|---|
| `POST /api/industry/planner/profit` | Profit of one to ten items at every location, best first, with the parts and each item's share at the picked `location`. 404 when nothing makes an item. |
| `POST /api/industry/planner/build-list` | Reads a pasted list: what can be built with amounts, and the names left out |
| `POST /api/industry/planner/improvements` | The same request as `profit`: batch sizes and the suggested one, and what the best helper adds. 30 a minute. |
| `PUT /api/industry/planner/refiners/{character_id}` | Switches "Refine for others" for the pilot's own character |
| `POST /api/industry/planner/refiners/{character_id}/ask` | Sends the pilot's message to a member who helps |
| `GET /api/industry/planner/stock` | The list the caller pasted as their stock; empty while their characters' assets count |
| `PUT /api/industry/planner/stock` | Replaces it with an EVE paste and names what was left out. At most 1,000 lines. An empty paste goes back to the assets; one without a known item changes nothing. 30 a minute. |
| `GET /api/industry/planner/ideas` | Up to three ships to start from |
| `GET /api/industry/planner/saved-plans` | The caller's unfinished plans, newest first |
| `POST /api/industry/planner/saved-plans` | Saves a plan: the same request as `profit` |
| `GET /api/industry/planner/saved-plans/{id}` | One plan with the step it is at, or `?stage=` another |
| `PUT /api/industry/planner/saved-plans/{id}` | Changes what the plan builds and works it out again |
| `PATCH /api/industry/planner/saved-plans/{id}` | Goes to a step, says its jobs run, picks who refines, switches the Discord message, or finishes it |
| `DELETE /api/industry/planner/saved-plans/{id}` | Deletes it |
| `POST /api/industry/planner/plans` with `exclude_strictly: true` | Buys every excluded part, even when something under it is built for another part. "Plan it" sends it, so both pages count the same parts. `max_job_hours` and `refining_tax_percent` are the settings of the same name. |

The ideas are the ships that sold for the most in the last four weeks, kept when they earn something and everything has a price, ordered by profit each times units sold. `refresh_build_ideas_task` works them out every hour (`build_ideas.py`); the page only reads the cache.

## Page

- `src/pages/industry/planner/index.astro`: `?type_id=&quantity=&blueprint=` for one item or `?items=<id>:<amount>:<blueprint>,…` for several, with `location`, `tab`, `build`, `buy` and `refiner` (a character id). A blueprint is a decryptor's type id, `none`, `invent` (not the pilot's own copies), or `me8-16`. Without an item it shows the search and the pilot's plans, or the ideas when there are none. `plan` is the saved plan it changes.
- `src/pages/partials/build_profit_component.astro` answers any change with the tabs, and the header out of band.
- `build_list_component.astro` reads a pasted list, `build_settings_component.astro` saves the settings, `build_stock_component.astro` shows and saves the pasted stock in the same dialog.
- `build_improvements_component.astro` is the header's hint, `refining_help_component.astro` the "Refine for others" switch, and `ask_refiner_component.astro` sends the message.
- `src/pages/industry/planner/plans/[plan_id].astro` is a saved plan; `?step=` looks at another step without moving the plan. `build_plan_component.astro` saves one, `build_plan_step_component.astro` shows and changes its steps.
- Blocks in `src/components/blocks/build_planner/` (`Plan*` for saved plans), helpers in `src/helpers/build_profit.ts` and `build_plan.ts`.
- A profit is green from 20% of the sale, yellow from 10%, orange below that and red for a loss (`profit_tone`).
