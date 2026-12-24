# An industry order's page

An order is a list of ships somebody (the contractor) wants built by a date. Its page has three tabs, a fourth for
pilots with ships to fit on it, and a gear for managers (#3817). The approved screens are in [design/buyback-and-orders](../design/buyback-and-orders/README.md).

| Tab | Page | What it shows |
| --- | --- | --- |
| Items | `/industry/orders/<id>/` | Contractor, delivery, the stat cards, and each ship with who claimed how many |
| Fittings | `/industry/orders/<id>/fittings/` | The ships the pilot has to fit, and their purchase lists. Only for pilots who have any: see below |
| Coordinators | `/industry/orders/<id>/coordinators/` | Who has each blueprint, and what buyback holds of the minerals and PI the order needs |
| Loyalty Points | `/industry/orders/<id>/loyalty-points/` | The LP the order's navy blueprints cost, and who offered how much |
| Order settings (gear) | `/industry/orders/<id>/settings/` | Date, delivery, contract to, campaign, fulfilled, and Cancel order. Pilots without the right are sent to Items |

## Offers are informal

An LP offer (`IndustryOrderLpOffer`) says "I can put in this much". The site sells nothing, moves no LP and shows no
ISK for it: the pilot and the contractor agree the price and the handover themselves (BearThatCares, 2026-12-23). To
sell LP to the alliance, a pilot uses [LP buyback](lp-buyback.md) instead. Offering minerals or PI is the same kind of
promise: it lists the pilot as a coordinator, without an amount.

- One offer for each pilot and LP currency on an order. Offering again changes the amount; the pilot can take it back.
- An offer is from 1 LP up to what the order needs. Several pilots together may offer more than that.
- Offering needs the orders onboarding, like claiming. A fulfilled order takes no more offers.
- Anyone who can open the order sees the offers, as they see who claimed ships.

## The Fittings tab

It opens the fitting orders tool (`/market/fitting_orders/`) with the order's ships filled in (#3891; screens in
[design/order-fittings](../design/order-fittings/README.md)). The pilot buys, moves and fits everything: the site does
none of it, and the tab says so.

| The line | Who has it on the tab | Ships and fit |
| --- | --- | --- |
| **Fitting included** is on | A builder who claimed some | What they claimed on all their characters and haven't delivered, with the order's fit |
| **Fitting included** is off | The order's owner: whose character it is for, or who submitted it | The whole line. They pick one of the site's fits for the hull, doctrine fits first |

- Needs `market.fitting_buy_orders.create`, like fitting orders. Each tab of an order asks
  `GET /api/industry/orders/<id>/fittings/access`; without anything on it, the tab is hidden and its address opens Items.
- Only ships show. A fulfilled order has none left to fit, but the lists made on it stay.
- **You pay in Jita** counts the fitting, not the hull: the lowest sell price on the stored Jita book, else the guide
  price. A fit with a part that has no price shows "No price yet".
- **Make purchase list** makes a `FittingBuyOrder` with its `industry_order` set, which opens at
  `/industry/orders/<id>/fittings/<list id>/`. It is an ordinary fitting order, so it is on `/market/fitting_orders/` too.
- Code: `backend/industry/helpers/order_fittings.py`, `frontend/app/src/components/blocks/industry/OrderFittings.astro`.

## What an order needs

`backend/industry/helpers/order_supply.py` works it out:

- **Minerals and PI:** the materials of the build planner's plan (`plan_build`) for each ship, added up. A plan takes a
  while and only changes with the SDE and the planner's settings, so each ship and quantity is kept for a day
  (`industry:ship_materials:v1`, a [cached rollup](../architecture/cached-aggregates.md)). A ship with no plan is named
  on the card and left out of the numbers.
- **In buyback:** what is in stock, plus the minerals in the ore in stock once refined. The same stock counts for every
  order, so two orders can both show it.
- **LP:** the cheapest LP store offer of each ship's blueprint, for every ship on the order. A ship with no LP
  offer needs none, and an order can need several currencies.
