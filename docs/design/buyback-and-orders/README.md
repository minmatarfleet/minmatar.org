# Buyback and industry orders: what changed, and how they are built up

Status: approved ([#3817](https://github.com/minmatarfleet/minmatar.org/issues/3817)). Both are built, with one change: an order
shows no ISK for an LP offer, because an offer is an informal promise ([how it works](../../industry/orders.md)). The screens are the images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number. The pilots,
portraits, stock and orders are made up.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Buyback tabs | One for each live page | Sell, Buy, History | Stock is what you buy from, and contracts are history |
| History | Sell contracts only | Buys and sells in one list, with a Type column and a filter | The two have to be told apart on every row |
| Buy orders and stock sales | On Buy | In History | They were shown twice |
| Stock list | The live table with a badge on each item | The Sell page's item grid | It had already been cleaned up there |
| Purchase form | "Location: Amamake" first | Paste box first, "You pick it up in Amo", then a Refining group | The first field was where ore is refined, and read as the pick-up |
| Small line in the stat cards | A total in ISK | When it was updated | One figure for each card |
| Order settings | A "Manage order" menu | The gear at the end of the tabs | Settings are a gear everywhere else |
| Coordinators | A list of people to contact | What buyback has of what is needed, one coordinator, and a way to offer more | Buyback already holds most of it |
| Buttons on Coordinators | Grey, beside each card's title | Red, at the foot of each card, naming the action | They were in the wrong place and didn't stand out |
| Loyalty Points on an order | Stockpile balances | What pilots offer | The balances went out of date |
| Rows on a phone | A button on each row | Tap to open, actions inside | There was too much on each row |
| Gaps | The site's defaults | One smaller set of gaps, below | Both sizes had too much empty space |

## Structure

**Buyback, desktop.** Buy is three stat cards, the form, then the stock in one column for each category. History is stat cards,
the filter, then Outstanding above Finished with the same columns, so both tables line up. Sell keeps its live content.
Members and the buyback team see every trade on History. Anyone else signed in sees only their own, and a signed-out visitor sees
the stat cards and a login button.

**Industry order, desktop.** Items keeps the live breakdown. Coordinators is three equal cards with their buttons on one line at
the foot. Loyalty Points is the need and the offers on the left, and the pilot's own offer on the right.

**Phone.** The same parts in a different structure, not the desktop stacked:

| Desktop | Phone |
| --- | --- |
| Buy: stat cards, form, stock | Stock with its value, then "Buy from stock" opens the form |
| Three refining fields | One button that says the choice: "Refine in Amamake, max skills" |
| History: stat cards and seven columns | No stat cards. Two lines a row: pilot and price, then type, date and size |
| Actions menu at the end of a row | Arrow on the left. The open row has the details and the actions |
| Sell: five steps | "How it works" opens them |
| Items: producers, progress and Actions in columns | Name and claimed, faces under them, actions in the open row |

## Style

| Element | Desktop | Phone | Site default (desktop, phone) |
| --- | --- | --- | --- |
| Page edge | Unchanged | 16 | Unchanged, 9 |
| Tabs to content | 32 | 24 | 90, 69 |
| Between sections | 32, and 24 on History | 24 | 60 on desktop |
| Inside a card | 20 to 24 | 16 | Up to 60, 18 to 38 |
| Icon to name | Unchanged | 8, and the second line starts under the name | |
| A row that can be tapped | | At least 44 high | |

- In demand and surplus are a green and a grey triangle with one key above the list, not a badge on each item.
- Sell and Buy are white, bold words in the first column. No badges.
- Progress bars are `--fleet-yellow`. Red is for the button that does the card's job. Row menus are the dark button.

## What the site has to build on, and what it lacks

- **Tabs:** `helpers/page_tabs.ts` and `SectionTabs`, including the gear for managers. The five buyback pages have separate
  addresses today, which should lead to the new tabs.
- **Gaps:** they come from `Wrapper.astro` and `PageBody.astro`, which every page uses. Someone has to decide whether the whole
  site gets tighter or only these pages.
- **Pick-up place:** `EveBuybackSettings.location`. Don't write "Amo" into the page.
- **Janice link:** `JANICE_API_KEY` exists and nothing uses it. Saving an appraisal and linking to it hasn't been tried.
- **Offers:** there is no model for offering minerals, PI or LP to an order. Coordinators have one each for blueprints, minerals
  and PI.
- **Need:** an order knows its ships, not the minerals, PI or LP they take.
