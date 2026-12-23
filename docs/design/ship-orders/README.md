# Ship orders: what changed, and how it is built up

Status: approved design, not built yet ([#3882](https://github.com/minmatarfleet/minmatar.org/issues/3882)). The screens are the images in this folder. Every
pilot, order, destination, price and stock count on them is made up.

Someone picks doctrine ships and a destination and sees one price. A supplier buys the parts, ships them, fits them there and makes
one contract to whoever ordered. It is a new page under Market and replaces nothing. Only people we add can see it, through the
shared setting described in [#3883](https://github.com/minmatarfleet/minmatar.org/issues/3883).

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Who can order | Every pilot | People we add, who can also supply | A new feature starts small |
| Sharing freight | Small orders to one place joined a shared run | One order is one freight haul | With a few people ordering for a fleet, there is nobody to share with |
| A small order | Waited for others to join | The button is off until the ships cover the route's minimum fee, and the line under it says roughly what to add | Follows from dropping shared runs |
| Who gets the ships | One contract to each pilot | One contract to whoever ordered, who pays by accepting it | They hand the ships out |
| The way in | Not drawn | A sixth card on the Market page, and links from Discord | It was the first question after the share |

## Structure

**Order.** Search and doctrine fits on the left, the order on the right: ships, destination, one price and one button. A card says
how many of that fit are already on contract at the destination.

**Your orders.** Every step from the start, with "Open in EVE" when the contract is up. An order can be cancelled until a supplier
takes it.

**Supply.** Open orders. The opened row shows the parts, the freight, the ISK required and what the supplier makes, before they take
it. Then three steps:

1. Buy the parts: a fitting order, already filled in.
2. Send them: the volume, collateral and reward, and the freight calculator filled in.
3. Contract the ships: the buyer, the price to copy and the place.

**Market page.** Six cards in two rows of three. People without access keep today's five in one row.

**Phone.** The same parts in one column: the order sits under the ships, rows lose their second column of figures, and buttons are
full width.

## What the site has to build on, and what it lacks

- **Buying the parts:** `FittingBuyOrder`, and its contract prices in `backend/market/helpers/fitting_buy_contract_prices.py`.
- **Freight:** routes and the calculator ([freight/pricing.md](../../freight/pricing.md)). A link can only fill in the destination today.
- **The card:** `landing_cards.ts` and `LandingCards.astro`, which have no row of six yet.
- **Finding the contract:** `backend/market/tasks.py` skips places that aren't `market_active`, so contracts elsewhere aren't matched
  to a fit.
- **Courier contracts can't carry assembled ships.** The parts travel, and the ships are fitted at the destination.
- **Not tried in game yet:** one item exchange contract holding a dozen fitted ships.
