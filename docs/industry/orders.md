# An industry order's page

An order is a list of ships somebody (the contractor) wants built by a date. Its page has three tabs, and a gear for
managers (#3817). The approved screens are in [design/buyback-and-orders](../design/buyback-and-orders/README.md).

| Tab | Page | What it shows |
| --- | --- | --- |
| Items | `/industry/orders/<id>/` | Contractor, delivery, the stat cards, and each ship with who claimed how many |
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
