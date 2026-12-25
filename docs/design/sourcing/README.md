# Sourcing parts for fitting orders: what changed, and how it is built up

Status: approved as a first pass on 2026-12-24 ([#3889](https://github.com/minmatarfleet/minmatar.org/issues/3889)). Built, except
the Discord message for each posting ([market-sourcing.md](../../market-sourcing.md)). The screens are the images in this folder. Every pilot,
order, amount, count, claim and date on them is made up.

Fitting orders gets a second tab, **Sourcing**. It recommends the parts that usually cost too much or run out when we order them. Whoever
runs fitting orders posts them, pilots buy them slowly in Jita, and we buy them from the pilots at a fixed price. Nothing on the
Orders tab changes.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Where it lives | A page of its own, then a tab beside a "Shopping list" | One new tab on Fitting orders: Orders, Sourcing | The parts are for fitting orders, and a second list of the same parts wasn't needed |
| What it starts from | A shopping list sorted into "Buy now" and "Wait" | Recommendations, which are then posted | The site should say what to buy ahead of time, not only sort an order that exists |
| Who buys | Us, with buy orders left up in Jita | Pilots, who claim an amount and contract it to us | It needs real people, and a price that is worth their time |
| What is recommended | Anything in 4 of the last 12 orders | Items that spiked or needed a substitution when we ordered them | Those are the items that cost us. An item used in every order can be cheap every time |
| What a pilot makes | "You make" | "You make up to" | Few of these items sell each day, so nobody can count on filling at the best buy price |

## Decided after the images

- Any signed-in pilot can claim, once they gave market access: their own orders, purchases and contracts. The claim dialog asks for it.
- A claim ends when the pilot has no buy order or purchase within 3 days, or hasn't delivered by the due date. The dialog shows both dates,
  Your items shows the next one, and a Discord message comes before each.

## Structure

**Sourcing, for whoever runs it.** Recommended: the item, why ("Spiked in 3 of 7 orders", "Substituted in 5 of 6 orders"), two weeks'
worth, and what we save. An opened row has the Jita prices, what we pay and the usual price. "Post to pilots" opens a dialog with
every amount filled in. Lines can be changed or taken off, and it says the most we can end up paying. After posting, Posted sits above
Recommended, with who claimed what and how much has arrived.

**Sourcing, for pilots.** Items needed: how many, what we pay each and what they can make. "Claim" asks for one amount. Your items then
sits on top, and the opened row has the two steps with every value to copy: buy in Jita, contract to us. An item can be given back.

**Discord.** One message for each posting, with the first three items and a button to the tab.

**Empty.** With nothing posted, one line says so.

## How the numbers work

- **Spiked:** we paid over 20% and over 10M ISK in total above the item's 30-day average.
- **Substituted:** the order bought something else in its place.
- **Recommended:** two or more spikes, or two or more substitutions, and used in two or more of the last 12 orders. Leave out an
  item with less than 6% between Jita buy and sell, because no pilot can make ISK on it.
- **What we pay:** halfway between Jita buy and sell, never above the 30-day average, fixed when the pilot claims.
- **What we promise:** everything claimed is bought if the pilot starts in 3 days and it arrives in 14, even if our plans change. That promise replaces a
  sourcing fee.
- **What nobody claims** is bought with the next fitting order, as today.

## Phone

| Desktop | Phone |
| --- | --- |
| Why, amounts and prices in columns | Under the item's name, with one figure on the right |
| Claim on every row | Claim in the opened row |
| Two steps side by side | One under the other |
| Dialogs in the middle | Sheets from the bottom |

## What the site has to build on, and what it lacks

- **Spikes:** `FittingBuyOrderItem.unit_price` against `EveMarketItemHistory` for The Forge.
- **Substitutions:** `FittingBuyOrder.shopping_allocations`. It is keyed by the item we wanted, with the items bought instead.
- **The price:** `EveMarketItemLocationPrice` for Jita has both buy and sell ([market-pricing.md](../../market-pricing.md)).
- **Claims:** LP buyback already has claims for part of an order, giving one back, a reminder after 24 hours and Discord messages
  ([lp-buyback.md](../../industry/lp-buyback.md)).
- **ESI can't place market orders.** Pilots do that in game, so the page gives them the values to copy.
