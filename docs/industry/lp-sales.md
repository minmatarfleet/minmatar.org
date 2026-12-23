# LP sales (Buy LP)

Pilots buy loyalty points from us, or the blueprints they pay for, on **Buy LP** (`/industry/loyalty/buy/`). The buyer sends the ISK first, in a contract; then the LP team sends the LP to their corporation, or the blueprints in a contract to their character. Selling LP to us is in [lp-buyback.md](lp-buyback.md).

Code: `backend/industry/helpers/lp_purchases.py` (prices, steps), `backend/industry/helpers/lp_purchase_discord.py` (tickets and team notices), `backend/industry/models/lp_purchase.py` (models), `backend/industry/endpoints/loyalty/*purchase*.py` and `get_buy_options.py` (API), `bot/app/lp_purchases/` (ticket buttons), `frontend/app/src/components/blocks/loyalty/` and `frontend/app/src/helpers/loyalty_trade.ts` (pages).

## Prices

| Part | What it is |
| --- | --- |
| LP | `quantity` x the currency's standard price (`default_isk_per_lp`) |
| LP store | Blueprints only: the ISK the LP store asks for them |
| Conversion fee | Blueprints only: `conversion_fee_percent` (10 to start) of the LP part, never of the LP store's ISK |

`quote()` works it out, and `BuyForm.astro` does the same sums while the buyer picks. The order carries the total the buyer saw; if the price or fee changed in between, the server refuses it instead of charging another amount. An order keeps the price and fee it was placed at.

The ships are the LP store offers for one blueprint that ask only for LP and ISK (`ship_offers`).

## Settings

In LP desk settings (`/industry/loyalty/settings/`), per currency:

| Setting | Field | When empty |
| --- | --- | --- |
| Standard price, conversion fee | `default_isk_per_lp`, `conversion_fee_percent` | Always set; every change is recorded in `IndustryLoyaltyPointPriceHistory` |
| LP for sale | `lp_for_sale` | Buyers see no amount |
| ISK contracts to | `purchase_contract_to` | Every order opens a ticket first, and the LP team says there who to send the contract to |
| Buy | `allow_buy` | Off: Buy LP says we aren't selling |

"LP for sale" less what open orders need is what a buyer sees as "today" (`lp_available`). Sending LP lowers it. When an order needs more, the page adds the day the rest should be in, from the LP pilots sold us per day lately (`lp_per_day`), after what open orders are still short of (`lp_owed`). Saving the settings only changes "LP for sale" when the number in the field was edited, so an order sent meanwhile still counts.

A standard price of 0 sells and buys nothing.

## Order states

```text
answering -> awaiting_isk -> isk_received -> completed
  answering or awaiting_isk -> withdrawn (the buyer) or cant_fill (the LP team)
  isk_received -> refunded (the LP team)
```

- **answering**: only orders with a ticket. The LP team presses **Take the order**.
- **awaiting_isk**: the page shows who to send the contract to, the ISK and the description (`LP <id>`) to copy.
- **isk_received**: the LP team has the ISK; the only way out is **ISK sent back** (refunded), once the team has returned it.
- **completed**: LP or blueprints sent.

A buyer has one open order at a time. The LP team (`industry.loyalty.manage`, or staff) moves orders on from the LP desk or, for orders with a ticket, from the buttons in it. Each step re-reads the order under a row lock, so two presses don't count twice.

## Who gets a ticket

Pilots with the `industry.loyalty.buy` feature (Alliance by default) order straight away. Everyone else gets a help ticket in the `supply.loyalty-points` category, and needs Discord connected for it. `open_lp_purchase_ticket_task` opens the thread and posts the order with its buttons; `update_lp_purchase_ticket_task` posts each step and closes the ticket when the order is over. The hourly LP sweep (`sweep_tickets`) opens tickets that never opened and closes ones left open after their order ended.

Orders without a ticket are announced to the LP team (`tell_team`), and so is a buyer withdrawing one. The buyer gets a notification (`industry.loyalty.purchase`, in their notification settings) when we have the ISK, when the order is sent, and when we can't fill it.
