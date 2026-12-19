# Fitting included on an order line

An industry order line can ask for fitted ships (#3557). On the create order
page each line has a **Fitting included** box. Ticking it opens a box for the
fit in EFT format. The line's item stays the hull, and the builder delivers
each hull fitted with that fit.

## What it means

- The line is the hull: same type, quantity, claims (partial claims included)
  and price as any hull line. The price is for the hull only; the builder
  buys the fitting.
- The whole fitting counts and nothing is dropped: every module, drone and
  cargo item. A charge loaded in a module counts as one charge per module
  line and is delivered as cargo, the count `fittings.eft.item_quantities`
  uses.
- Named modules and LP items are allowed. The produced-only rule checks the
  hull only.
- The fit must be for the line's hull, and every item must be a known type.
  The API refuses the order otherwise.

## What the builder sees

On the order breakdown, the claim dialog and the delivery contract page, a
fitted line says "Fitting included" and shows:

- that the fitting is part of the delivery and of the contract the builder
  makes,
- the fitting's m3 for the ships in question (the hull not counted); the
  claim dialog, which can't know how many ships will be claimed, gives it per
  ship,
- a button to copy the EFT,
- **Review a Jita fitting order**, which opens the new fitting buy order page
  with the EFT and the number of ships filled in. Nothing is ordered until the
  pilot presses Create order there (members who can create fitting orders who
  have claimed ships on the line, for the ships they claimed; not in the claim
  dialog, which is a form of its own). That page's Create order
  button locks after the first press, so a double click places one order.
- the fitting's contents, grouped as modules, drones and cargo.

## Code

- `IndustryOrderItem.fit_eft` (migration 0063); `fitting_included` is true
  when it is set.
- `backend/industry/helpers/order_fits.py`: `check_fitting` (hull, unknown
  items, contents, m3), `line_fitting` for responses, `order_line_label` for
  notifications.
- `POST /api/industry/orders` takes `fit_eft` on an item. The list marks a
  line with `fitting_included`; the detail and breakdown carry `fitting`
  (name, EFT, m3, contents).
- Website: `src/pages/industry/orders/create.astro` (the box),
  `src/components/blocks/OrderFitting.astro` (the panel),
  `src/helpers/order_fits.ts`.
