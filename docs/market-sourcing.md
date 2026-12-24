# Sourcing

Parts that fitting orders keep paying too much for, or can't get, bought ahead of time by pilots ([#3889](https://github.com/minmatarfleet/minmatar.org/issues/3889)). The market team posts them, any signed-in pilot claims an amount, buys it in Jita with their own ISK and contracts it to whoever posted it, who pays by accepting the contract in EVE. The site never holds ISK and can't place market orders.

Code: `backend/market/sourcing/` (`recommend.py`, `pricing.py`, `service.py`, `follow.py`, `state.py`, `messages.py`), `backend/market/endpoints/sourcing/`, `backend/market/models/sourcing.py`. Design: [design/sourcing/README.md](design/sourcing/README.md).

The tab is `/market/fitting_orders/sourcing/` (`frontend/app/src/components/blocks/sourcing/`, one partial, `sourcing_component`). A pilot from outside the alliance who opens Fitting orders lands on it and doesn't get the Orders tab. An item the pilot has claimed, or let fall off, isn't under Items needed for them. Not built yet: the Discord message for each posting, until its channel is chosen.

## Who can do what

| Action | Who |
| --- | --- |
| See the items needed and claim | Any signed-in pilot, also from outside the alliance. Claiming needs their main character's market orders, wallet and contracts scopes (all in Basic) |
| See recommendations and who claimed what, and post | `market.manage` (the market tribe group) and superusers. Posting needs the main character's contracts scope: the site finds the pilots' contracts in that character's list |

Nobody can claim what they posted themselves.

## Settings

One row, **Sourcing settings** in the Django admin. The defaults hold until someone saves it. A change counts for new postings and claims.

| Setting | Default |
| --- | --- |
| Most ISK we can still end up paying, for open postings and for claims on closed ones | 5B |
| Most ISK of unpaid claims for one pilot | 1B |
| Days to put a buy order up | 3 |
| Days from posting to delivery | 14 |
| Spike | over 20% and over 10M ISK in total above the 30-day average |
| Recommended | 2 or more spikes, or 2 or more substitutions, and used in 2 or more of the last 12 orders with prices filled in |
| Smallest gap between Jita buy and sell | 6% |

To stop a posting, set its **closed at** in the admin. Nobody can claim more of it, and claims already made stand.

## Prices

We pay halfway between Jita buy and sell, never above the 30-day average. Posting fixes the most we pay for one; a claim takes that day's price if it is lower, and keeps it. "You make up to" is that price less Jita buy and a 1.5% broker's fee, so a pilot with worse skills, or who has to outbid others, makes less.

The recommendations read months of orders, so Celery works them out (`RECOMMENDATIONS`, kept 6 hours) and the page adds that moment's prices.

## A claim

`follow_sourcing_claims` runs every ten minutes. It only reads what the site already stores.

| What happens | Result |
| --- | --- |
| An open buy order in the Forge, a purchase since the claim, or a contract, on any of the pilot's characters | The claim has started |
| A contract from the pilot to the payer with only that item, in Jita 4-4, for at most the agreed price, issued before the due date | Counted. Several contracts can fill one claim |
| We reject a counted contract or let it expire | The pilot gets at least 3 more days to send it again, and a message |
| Any other contract with the item | It starts the claim but isn't counted, and the pilot is told once what is wrong with it |
| The payer accepts the contract | Paid. An accepted contract counts even if something was wrong with it, for every claimed item it holds |
| No start within 3 days | The claim ends, and the amount is for others again. That pilot can't claim the item again in this posting |
| Not all delivered by the due date | The rest ends the same way, and the pilot is told. What is on a contract is still bought |
| The payer's account is gone | The claim ends |
| The pilot's account is gone | The claim ends, once a contract that is up is settled |

A date passes only once the site has read the pilot's orders and purchases and the payer's contracts an hour or more after it (ESI's answers can be an hour old), or a day later if it can't, so someone who acted in time isn't cut off by a slow sync. A pilot gets a Discord message a day before the first date and two days before the second.

Giving an item back returns what isn't on a contract. Claiming it again keeps the first claim's 3 days, so an item can't be held by giving it back and claiming it over and over.

## What is read from ESI

Nothing on a page. The character sync reads the pilot's market orders every 2 hours and wallet every 6 hours until the claim has started, then goes back to its usual pace, and the payer's contracts every 15 minutes while a claim is open (`sourcing_starters` and `sourcing_payers` in `backend/eveonline/character_sync.py`).
