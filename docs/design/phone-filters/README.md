# Filters on phones: what changed, and what it builds on

Status: built ([#3981](https://github.com/minmatarfleet/minmatar.org/issues/3981)). The screens are the images in this folder, taken from the real pages with a
prototype change and made-up numbers. Desktop stays as it is.

It covers the Filters panel of Market orders and Contracts (Market seeding, Advanced) and of Loyalty Points (Advanced).

## What was wrong

| Part | Before, at 393 x 695 |
| --- | --- |
| Panel | Taller than its 88vh limit, so "Show 392 items" is cut off. It floats over the middle of a page that isn't dimmed |
| Title row | "Filters", Clear and the X sit at three heights |
| Stock choices | Four choices wrap, which leaves Overpriced alone on a second line |
| Tick boxes | 17px tall and 26px apart |
| Order | Sort is between the stock choices and the item types, and tech comes after the types |

The approved market seeding design (`docs/design/market-seeding/phones.webp`) already had a sheet from the bottom, one line of
choices and roomy rows. The build used the shared desktop dialog.

## Structure

- A sheet from the bottom edge, full width, over a dimmed page. At least 48px of the page stays visible above it.
- Three parts: a title row, a middle that scrolls when the phone is small, and a foot with the one button. The title row and the foot
  never move.
- The title row has "Filters", Clear and the X on one centre line. Clear shows only when something is picked. Loyalty Points
  starts with filters on, so it says Reset and always shows.
- From top to bottom: the stock choices on one line, item type, tech, sort. Sort is last because it hides nothing.
- Types and tech are tick boxes in two columns, read downwards. Several can be ticked in each. Tech is a single choice in
  production today.
- The number beside each type is gone on phones, because the button counts as you tick ("Show 15 items").
- With no match the button says "No items match" and is disabled.
- Contracts keeps its doctrine menu, because there are too many doctrines for tick boxes.
- Loyalty Points: "Sell to" is one line of three (Jita buy, Jita sell, 7-day average).

## Style

| Element | Look |
| --- | --- |
| Sheet | Page edge 16px, 12px between groups, 1px `--border-color-hover` along the top, page behind at 70% black |
| Title row | 52px high, title 28px, Clear and the X each 44px high |
| Choices | `ChipGroup` `segmented`, never wrapping, 44px high, 14px text, the segments fill the width |
| Tick boxes | 44px rows, 20px box, 14px label, columns 46% and 54% so "Ammo and charges" fits at 360px |
| Foot | 1px line above, 12px over the button and 16px under it, full-width primary button |

## How it is built

- The sheet is the phone drawer every modal uses (`docs/design/phone-drawers/README.md`), so both sets of filters stay in
  `DialogButton`. No component of its own was needed.
- `DialogButton`'s `bar` slot puts Clear or Reset beside the X. The class `dialog-foot` keeps the Show button at the bottom edge,
  clear of the phone's home bar. Both work for any drawer, and neither changes the desktop dialog (`styles/components/_drawer.scss`).
- `styles/components/_filter-sheet.scss` draws what is inside: the one-line choices and the two columns of tick boxes. The tick itself is
  `styles/mixins/_tick.scss`, shared with `market_seeding/SeedingTick`.
- Market seeding's drawer is now drawn by `FilterLine` (`docs/design/search-and-filters/`), like every list that uses it. Its stock
  choices are rows to pick instead of a segmented line, and tech has several ticks on a desktop too.
- Loyalty Points uses the same form on desktop and phones. Its phone look is CSS over the desktop radios and ticks, and its Show button
  has no number, because the list is fetched after it is pressed.
