# Ship orders

Ship orders (`/market/ship-orders/`, #3882) lets a pilot order fitted doctrine ships to a place. Another pilot buys the parts in Jita,
sends them by alliance freight and puts all ships on one contract to the buyer. The site moves no ISK and no items: the buyer pays
when they accept the contract. The design is in [design/ship-orders/](design/ship-orders/README.md).

Code: `backend/market/ship_orders/` (`pricing.py` places, fits and prices; `service.py` every change a pilot makes; `follow.py`
reads the contracts; `messages.py` the messages; `state.py` what the pages show), `backend/market/endpoints/ship_orders/`,
`backend/market/models/ship_order.py`. Pages: `frontend/app/src/pages/market/ship-orders/`, one partial for each tab
(`src/pages/partials/ship_orders_*_component.astro`), blocks in `src/components/blocks/ship_orders/`.

## What can be ordered, and where to

- **Places**: the destinations of the active freight routes from Jita that are priced by volume and that the pilot may see. The
  staging comes first.
- **Ships**: every fit of a doctrine, except capital hulls (over 350,000 m³ packaged). A fit with a part that has no price in Jita
  is shown and can't be ordered.
- **Smallest order**: the volume must cover the route's minimum fee, for each freight contract the order takes. The page says about how many more ships are needed.
- **Limits**: 50 ships in an order, 10 live orders for each pilot (`service.py`).
- The buyer's main character must have contract access, because the site follows the order by that character's contracts.

## The price

`parts + freight`, plus the markup, for each ship:

- **Parts**: the lowest sell price in Jita, or the guide price ([market-pricing.md](market-pricing.md)) when nobody sells the item.
- **Freight**: the ship's packaged volume and value at the route's rates ([freight/pricing.md](freight/pricing.md)). An order too
  big for one freight contract is split evenly over several.
- **Markup**: 10%, the supplier's ISK. Change it in the Django admin under Ship order settings.

The price is fixed when the order is placed. If it went up since the page loaded, the order is refused with the new price.

## An order's life

| Status | Means | Moves on when |
| --- | --- | --- |
| `open` | No supplier yet | A supplier takes it, the buyer cancels, or 7 days pass (`lapsed`) |
| `buying` | Taken; a filled-in [fitting order](market-pricing.md) is made for the supplier | The supplier marks it as bought, or the contract is up |
| `bought` | Parts bought | The supplier marks it as sent, or the contract is up |
| `sent` | On the way | The contract is up |
| `ready` | The buyer has a contract to accept | They accept it (`done`), it is withdrawn (back to `sent`), or it isn't accepted in 7 days (`released`) |
| `released` | The supplier may sell the ships | Still `done` if the buyer accepts within 28 days |

- **Ready day**: 2 days for a supplier to take it, 1 to buy, and the route's days to deliver. It moves later when it is taken late.
- A supplier can give an order back until the contract is up. It opens again at the same price.
- When a fit was edited since the order, the supplier's list and the check use the fit as it was when they took it. The price stays.
- When the supplier deletes their account the order opens again, and when the buyer does it ends. A contract that is up runs on.
- An order isn't released until the contracts were read after the deadline, for a day at most.
- A buyer can cancel until the order is taken, and again when it is more than 3 days late.

## Finding the contract

`[Market] Follow ship orders` (every 10 minutes, `market.tasks.follow_ship_orders`) reads only contracts the site stored. The
[character sync](architecture/character-sync.md) reads the contracts of both main characters every 15 minutes while an order is live.

A contract belongs to an order when it is an item exchange from any of the supplier's characters to the buyer's main character, made
after the order was taken, with exactly the hulls ordered. It must ask no more than the price, want no items and be at the ordered
place. When something is wrong only the supplier is told, and the page says what. Missing modules don't stop it: the buyer sees them
listed before accepting. With several orders of the same ships between two pilots, the contract goes to the order it fits best
(no problem, then fewest missing parts, then closest price).

**Open in EVE** opens the contract in the buyer's client (ESI `ui/openwindow/contract`, scope `esi-ui.open_window.v1`). Without
that scope the page says where to find the contract in game.

## Messages

`market.ship_orders.buyer` and `market.ship_orders.supplier` ([notifications](notifications/README.md)), by Discord DM.

## Turning it on

While it is in testing, `market.ship_orders` is an `auth_group` feature wired to the auth group `Ship Orders Testers`
([feature catalog](auth/feature-catalog.md)). Testers can order and supply. Nobody else gets the card, the pages or the API.

1. Create the group `Ship Orders Testers` (Groups), then wire it to `market.ship_orders` (Pilot features). `sync_pilot_features`
   does the wiring itself on the next deploy.
2. Add pilots to the group on their user page. It takes two: nobody can supply their own order.
3. Before a big order, check in game that one item exchange contract takes a dozen assembled, fitted ships.
4. Open it in a pull request: give `market.ship_orders` the `affiliation` scope with Alliance in
   `backend/groups/features/registry.py`.
