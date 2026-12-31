# LP sales (Buy LP)

Pilots buy loyalty points from us, or the blueprints they pay for, on **Buy LP** (`/industry/loyalty/buy/`). The buyer sends the ISK first, in a contract; then the LP team sends the LP to their corporation, or the blueprints in a contract to their character. Most alt corporations have no row of their own in our database, so EVE names those (`_corporation_names` in `backend/industry/helpers/lp_purchases.py`, kept for a day); one EVE can't name right now is left out. Selling LP to us is in [lp-buyback.md](lp-buyback.md).

Code: `backend/industry/helpers/lp_purchases.py` (prices, steps), `backend/industry/helpers/lp_purchase_discord.py` (tickets and team notices), `backend/industry/models/lp_purchase.py` (models), `backend/industry/endpoints/loyalty/*purchase*.py` and `get_buy_options.py` (API), `bot/app/lp_purchases/` (ticket buttons), `frontend/app/src/components/blocks/loyalty/` and `frontend/app/src/helpers/loyalty_trade.ts` (pages).

## Prices

| Part | What it is |
| --- | --- |
| LP | `quantity` x our selling price (`sell_isk_per_lp`), or the volume discount the order reaches |
| LP store | Blueprints only: the ISK the LP store asks for them |
| Blueprint fee | Blueprints only: `conversion_fee_percent` (10 to start) of the LP part, never of the LP store's ISK |

The selling price is separate from what we pay pilots (`default_isk_per_lp`, see [lp-buyback.md](lp-buyback.md)). A volume discount (`IndustryLoyaltyPointVolumeDiscount`) starts at an amount of LP and sets the price of the **whole order**, not only of the LP above it (`selling_rate`). It started at 750 ISK/LP, 740 from 5,000,000 LP and 725 from 10,000,000 LP. Supply isn't limited: we don't keep or show an amount for sale.

`quote()` works it out, and `BuyForm.astro` does the same sums while the buyer picks. The order carries the total the buyer saw; if the price or fee changed in between, the server refuses it instead of charging another amount. An order keeps the price and fee it was placed at.

The ships are the LP store offers for one blueprint that ask only for LP and ISK (`ship_offers`).

## Settings

The gear on the LP pages (`industry.loyalty.settings`) opens **Minmatar LP prices** over the page (`?prices=1`, `LoyaltyPrices.astro`):

| Setting | Field | Notes |
| --- | --- | --- |
| We buy at | `default_isk_per_lp` | What Sell LP offers |
| We sell at | `sell_isk_per_lp` | Never below what we buy at. Empty (Django admin only): Buy LP says we aren't selling |
| Volume discounts | `volume_discounts` | Each must be cheaper than the one before, and not below what we buy at |
| Blueprint fee | `conversion_fee_percent` | |
| Buyers send ISK to | `purchase_contract_to` | Empty: every order opens a ticket first, and the LP team says there who to send the contract to |
| We buy LP, We sell LP | `allow_sell`, `allow_buy` | Named from the pilot's side in the code. Off: that page says it is paused |

Every save writes an audit entry, and price and fee changes also go to `IndustryLoyaltyPointPriceHistory`. Other currencies, the LP accounts and their contacts are edited in Django admin.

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
