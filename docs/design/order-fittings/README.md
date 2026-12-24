# Fittings tab on industry orders: what changed, and how it is built up

Status: approved and built ([#3891](https://github.com/minmatarfleet/minmatar.org/issues/3891)); how it works is in
[orders.md](../../industry/orders.md#the-fittings-tab). The screens are the images in this folder. Every
pilot, order and order price on them is made up.

An industry order gets one new tab, **Fittings**. It opens the fitting orders tool from inside the order, with the ships already
filled in. The tool, the page at `/market/fitting_orders/` and the order's other tabs stay as they are.

| The item | Who uses the tab | What is filled in |
| --- | --- | --- |
| **Fitting included** is on | The builder | The ships they claimed, with the order's fit |
| **Fitting included** is off | The order's owner | The order's ships. They pick a fit for each |

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Scope | A freight step, pay for the fitting, a new delivery contract total and a new Create order form | One new tab | It was asked for as an addition. Nothing about fitting orders was meant to change |
| Rows on the canvas | By screen | By case: fittings on, fittings off | The setting decides who does the work |
| Tab name | Fitting orders | Fittings | The shortest word that is clear |
| Main button | Order fittings | Make purchase list | "Order" sounded as if someone would deliver them |
| Who does the work | Not said | "You do all of this yourself" on the tab, "Nobody buys or moves these for you" above the tool | Pilots could think the alliance imports the fittings |
| Ship pictures | 200px renders | 48px icons | Far too big for a form with one row per ship |

## Structure

**The tab.** The steps the pilot does (Buy, Move, Fit, and Deliver for a builder), one row per ship (icon, name, ISK a ship, fit,
number of ships), what they pay in Jita, and one red button.

**The tool.** A line back to the list, the box that says nobody does it for them with a link to the freight calculator, then today's
three steps, unchanged.

**Coming back.** The pilot's purchase lists on this order, each with the ships in it and the step it is on.

**Phone.** One column. The steps become four short lines, and the button is full width. The tool looks as it does on a phone today.

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Ship icon | 48 | 48 |
| Ship icon in the list | 32 | 32 |
| Inside a card | 24 | 16 |
| Between cards | 16 | 24 |

- The box above the tool has a `--fleet-yellow` border. It is the only outlined box on the page.
- One red button on each screen. "Create freight contract" is grey.

## What the site had to build on, and what it lacked

- **The tab:** `order_tabs()` in `frontend/app/src/helpers/page_tabs.ts` and `components/blocks/industry/OrderPage.astro`.
- **The tool:** the partial `fitting_buy_order_component.astro`, which already loads on its own. Its Actions menu sits in the title of
  today's page, so it needs a place in the tab: the line with "All fittings".
- **The fit:** `IndustryOrderItem.fit_eft` ([order-fits.md](../../industry/order-fits.md)).
- **Missing:** a `FittingBuyOrder` doesn't know which industry order it was made from. The list needs that link, left empty for every
  other fitting order.
- **The price of an order line is for the hull only**, so the owner sets one that covers the fitting.
