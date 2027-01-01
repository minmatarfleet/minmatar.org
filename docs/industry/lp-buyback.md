# LP buyback (Conversion desk)

Pilots sell loyalty points to us on **Sell LP** (`/industry/loyalty/`): they pick a character, or a corporation under **Sell from a corporation**, and an amount, and the page then shows the sale's steps and what to do now (`helpers/loyalty_trade.ts` in the frontend). The Conversion Team works the orders on the LP desk (`/industry/loyalty/desk/`) and can post buy orders there. Each order gets a Discord forum thread, and an hourly sweep reminds whoever owes the next step and cancels orders their poster abandoned. This page describes the rules as the code applies them. Price sources for LP store conversion are in [market-pricing.md](../market-pricing.md); this page covers the buyback orders only. Pilots buying LP or blueprints from us are in [lp-sales.md](lp-sales.md).

Code: `backend/industry/helpers/lp_market_orders.py` (orders), `backend/industry/helpers/lp_buyback_sweep.py` (timers), `backend/industry/helpers/lp_buyback_discord.py` (threads and pings), `backend/industry/endpoints/loyalty/` (API), `backend/industry/models/lp_store.py` (models).

## Who can do what

| Action | Who | Check |
| --- | --- | --- |
| Sell LP | Alliance, Militia, Associate by default | `industry.loyalty.trade` feature |
| Post a buy order, claim, move an order along | The LP buyback tribe group (`supply.loyalty-points`) | `industry.loyalty.manage` feature, or `is_staff` (`can_manage_buyback` in `backend/industry/endpoints/loyalty/auth_helpers.py`) |
| Press **LP sent** / **ISK sent** in the Discord thread | The pilot the order is waiting on, or a manager | `post_order_discord_ack.py` |
| Cancel an order | Its poster while it is still `open`; a manager at any status | `patch_order.py` |
| Release a claim | The claimer (their own claims) or a manager (all claims) | `delete_order_claim.py` |

The site's sell desk only trades Tribal Liberation Force LP (`tlf_currency` in `frontend/app/src/helpers/loyalty_order_stats.ts`). The backend accepts any active currency (`IndustryLoyaltyPoint.is_active`) whose `allow_sell` / `allow_buy` flag permits the side.

## Pricing tiers

Each currency (`IndustryLoyaltyPoint`, edited in Django admin; the gear on the LP pages edits Tribal Liberation Force's) has two published prices for LP pilots sell us. What we sell LP at is separate: see [lp-sales.md](lp-sales.md). Sell LP offers the standard one; express orders can still be posted through the API:

- **Standard** (`default_isk_per_lp`): the order fills as volume and the market allow. A buy order (Conversion Team only) may name its own ISK/LP; otherwise the standard price is used. A sell order always uses the published price: any ISK/LP the seller sends is ignored. The same value prices navy BPCs in the industry planner.
- **Express** (`express_isk_per_lp`): the alliance settles within 24 hours of posting (`EXPRESS_SLA`). Express orders always use the published express price. Leave the field empty to turn express off for that currency.

Every price change is recorded in `IndustryLoyaltyPointPriceHistory` with its tier and the admin who made it.

Sell orders are posted in multiples of `SELL_LP_INCREMENT` (100,000 LP) up to `MAX_SELL_LP` (2,500,000 LP). A pilot can have one sell order in progress at a time, across all currencies (`MAX_ACTIVE_SELL_ORDERS_PER_PILOT`, any status in `ACTIVE_STATUSES`): the next one can be posted once it completes or is cancelled. Buy orders have no cap or limit.

A seller can name the character the LP comes from (`seller_character_id`, one of their own), or instead the corporation whose LP wallet it comes from (`seller_corporation_id`). `GET /api/industry/loyalty/sell-options` lists the corporations they can name: the player corporations their characters are in. EVE has no endpoint for a corporation's LP, so the amount is always typed. The order's thread, its page and the LP desk say which corporation the LP comes from; the ISK still goes to the pilot. `GET /api/industry/loyalty/my-lp` reads each character's LP from ESI for the form (`backend/industry/helpers/character_lp.py`, cached 10 minutes); a character whose token lacks `esi-characters.read_loyalty.v1` shows **Show LP** instead, and the pilot can type the amount.

## Order states

`IndustryLoyaltyPointMarketOrder.status` moves only along `ALLOWED_TRANSITIONS`:

```text
open -> claimed -> awaiting_lp -> awaiting_isk -> completed
  any of the first four -> cancelled
```

- **open**: posted, nobody has taken it. Managers can claim all or part of it (`IndustryLoyaltyPointMarketOrderClaim`).
- **claimed**: a claimer has it; the next step is confirming where the LP goes. Moving to `awaiting_lp` needs a destination character.
- **awaiting_lp**: the LP sender owes the LP. On a sell order that is the poster; on a buy order, the claimer.
- **awaiting_isk**: LP has moved; the ISK payer owes ISK. On a sell order that is the claimer; on a buy order, the poster.
- **completed**: a completed sell order posts its ledger entries (`post_sell_order_completion_ledger`).

Every status change stamps `status_changed_at` and clears `stalled_reminder_at`, which is what the timers below read.

## Timers (hourly sweep)

`sweep_lp_buyback_orders_task` runs every hour (at minute 25, `app/settings_celery.py`). Durations are constants in `lp_buyback_sweep.py`:

| Situation | What happens |
| --- | --- |
| The poster owes the next step before LP has moved (`claimed` or `awaiting_lp`, `PRE_LP_STATUSES`) | One reminder in the thread after `REMIND_AFTER` (24 h). Auto-cancel after `AUTO_CANCEL_AFTER` (48 h), and never sooner than 24 h after the reminder (`MIN_WARNING_BEFORE_CANCEL`). The cancel re-checks under a row lock, so pressing **LP sent** during the sweep wins. |
| A claimer owes a step, or ISK is owed (`awaiting_isk`) | Pinged every 24 h. Never cancelled: a slow claimer never costs the poster their order, and cancelling after LP moved would strand the seller. |
| Open for `STALE_OPEN_AFTER` (7 days) with no taker | One weekly digest to the Conversion Team alert channel. |
| An active order has no thread 10 minutes after posting | The thread is created again. |
| A thread is still open for a completed or cancelled order | It is archived. |

Cancelling from the site, Django admin or the sweep posts who cancelled and why in the thread and then archives it (`announce_lp_buyback_cancel_in_thread` in `backend/industry/signals.py`). Deleting an order closes its thread.

## Discord

- Order threads go to the forum channel the `lp_buyback` forwarding rule names; the weekly digest goes to the channel of the `lp_conversion_alert` rule ([channel-forwarding.md](../notifications/channel-forwarding.md)). Without a rule the sweep skips that part.
- Status changes, claims and claim releases are announced after the database commit, from Celery (`notify_lp_buyback_order_status_changed_task`, `notify_lp_buyback_order_claimed_task`, `notify_lp_buyback_order_claims_released_task`), so a Discord delay never holds a web request and the worker never reads the order before the change is saved. Before that fix a full claim could lose its Awaiting LP post; migration `industry 0057` reposts it once for orders still waiting on LP, only where the thread has none (`repost_missing_awaiting_lp`).
- The thread buttons (**LP sent**, **ISK sent**) call `POST /api/industry/loyalty/orders/{id}/discord-ack` through the bot.
- When several claims share an order, the awaiting-ISK post and its reminders have a line per claim: who pays, their part, and to whom. **ISK sent** completes the whole order, so the post asks whoever can press it to wait until every part is paid.

## Stats

`GET /api/industry/loyalty/stats` (`backend/industry/helpers/lp_order_stats.py`) gives the LP desk, and "Half of sales are paid within..." on Sell LP, their rolling numbers: by default the last 30 days (`DEFAULT_STATS_DAYS`), split into standard and express, plus 12 weeks of completed LP (`WEEKLY_WEEKS`).

## Admin overrides

Prices, `is_active`, `allow_buy` / `allow_sell` and the express switch are edited on the currency in Django admin. Orders can be edited or cancelled in admin; a cancel there gets the same thread notice as one from the site.
