# Buyback sell page: what changes, and what it builds on

Status: approved design, not built yet ([#4079](https://github.com/minmatarfleet/minmatar.org/issues/4079)). The screens are the images in this folder. The pasted
items and the numbers of ships in them are made up, so don't use them to check a build.

A pilot comes here to turn a hangar of ore and planetary goods into ISK: paste, see the offer, make the contract. This replaces the
Sell part of [buyback-and-orders](../buyback-and-orders/README.md). Buy and History stay as they are.

## Where everything went

| Today | New |
| --- | --- |
| Sell: intro, five steps, paste box | The paste box, whose hint says how to copy. The two rates and both stations are beside it |
| Sell: "Full Jita buy for items in demand" | The rates from the settings, in the card and behind the `?` on the title |
| Sell: yellow number and "used in" pop-up | An in-demand item opens in place: ships ordered in the last 90 days, then the grades we buy |
| Buyback offer: a page | The same tab. The offer and Copy price are beside the items |
| Buyback offer: Category column | Cut. The icon says it |
| Buyback offer: "In demand" and "Surplus" badges | The green or grey triangle beside the rate |
| Buyback offer: price each | On hover, over the rate |
| Buyback offer: Not accepted, at the bottom | "Leave out of the contract", first, in a red outline |
| Buyback offer: New paste | The pasted text stays on top. On a phone, Paste again |
| Buyback Contract: a page with four steps | Four fields under the offer: Type, To, From either station, I will receive |
| Buyback Contract: FAQ and "may take some time" | Behind the `?` |

## What changed while designing it

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Paste box and rates card | Different heights | Both end level, Appraise included | Two boxes side by side read as one row |
| Stations | Names only | The icon of each structure (an Athanor in Amo, an Azbel in Gukarla), wherever one is named | Every other thing on the page had its picture |
| Number on an in-demand item | Kept from the live page | Gone | Nobody could say what it counted |
| "In demand" | A triangle | Opens to the three ships ordered most, with how many, and the rest behind "16 more" | It should say why without taking over the page |
| Rates | Read from the settings | Kept | They are set in the database, and can change there |

## Structure

It follows the List layout in [page-layouts](../page-layouts/README.md).

| Element | Desktop | Phone |
| --- | --- | --- |
| Page | Main column and the layout's side column, 32 apart | One column. Rates first, or the offer first once there is one |
| Before pasting | Paste box and Appraise fill the height of the rates card | Paste items, in the bottom bar, opens the paste drawer |
| After pasting | The pasted text shrinks to 82 high. The side card stays in view on scroll | The offer and contract fields, then what to leave out, then the items |
| Item row | 48 high: item, amount, Jita buy, we pay, total. Largest total first | Two lines: name and total, amount and rate |
| What we buy | The item grid, a column for each category | Categories closed, each with the triangles it holds |
| All the ships | A 480 wide window | A drawer from the bottom |
| Nothing we buy | "We don't buy these", beside the rates, then What we buy | The same, stacked |

- **Type:** Norwester at 48 for the title and rates, 40 for the offer (32 from ten billion ISK) and 24 for headings. Montserrat at 16, and 14 in grey.
- **One red button:** Appraise, then Copy price.

## What the site has to build on, and what it lacks

- `BuybackItemGrid`, `ItemPicture`, `ClipboardButton`, `PageHelp`, `PageLayout` and `DialogButton` cover the screens.
- `demand_quantities_from_recent_orders` (`backend/buyback/helpers/metrics.py`) decides what is in demand from the last 90 days of orders. It
  adds up materials and forgets which product they were for. The page needs the product and how many, worked out in the same pass and stored.
- `used_in` (`backend/buyback/helpers/annotate.py`) lists every product an item could go into. Don't use it for the reason.
- **Orders hold more than ships.** Change "For ships ordered" when an item is wanted for something else.
- **Structure types** aren't in the buyback settings. They hold the station's id and name.
- **Two stations are accepted** and the live FAQ names one. Always list what the settings return.
- **Fixed text** in `ui.ts` (`buyback.intro_short`, `buyback.faq.1_text`) says "full Jita buy". It isn't what the settings pay.
- **The old addresses** for the offer and the contract should lead to the Sell tab.
- **Not drawn:** a name in the paste that we don't know, and an appraisal that fails. Keep the pasted text in both.
