# Bottom drawers on phones: what changes, and what it builds on

Status: built ([#3987](https://github.com/minmatarfleet/minmatar.org/issues/3987)). The screens are the
images in this folder: the site's own pages with a prototype style on top, and made-up data. "Freight systems" in
`production.webp` is the live site. Desktop has its own look since
[#4129](https://github.com/minmatarfleet/minmatar.org/issues/4129): see "Pop-ups" in `docs/frontend-design.md`.

The rule: on a phone, every modal slides up from the bottom edge.

## What was wrong

| Part | Before, at 390 x 844 |
| --- | --- |
| Position | Fixed 75px from the top, away from the thumb. Short ones float over the page |
| Page behind | Mostly not dimmed, and it still scrolls |
| Title row | The X sits in the corner, higher than the title |
| Edges | Content starts 28px in |
| Posts, guides, reports and fittings | Fill the whole screen, so they look like a new page |

## Structure

- Full width, on the bottom edge, as tall as its content. It stops 48px from the top, so the page always shows, and then the content
  scrolls.
- The title and the X share one line and never move.
- The main button is full width at the end of the content, and the second one is plain text under it. It isn't fixed to the
  foot, because the questions above it have to be answered first. The Filters sheet
  ([phone-filters](../phone-filters/README.md)) does fix its button, because every filter is optional.
- The keyboard pushes the drawer up, and the button stays in view above it.
- The X, the dark area and finishing the task all close it.
- Posts, guides, reports and fittings are the same drawer at its full height. "Open full page" becomes an icon, on
  desktop too, and the title may take two lines. What is inside them is in [phone-page-previews](../phone-page-previews/README.md).
- The phone menu and the small dropdown menus aren't modals. They stay as they are.

## Style

| Element | Look |
| --- | --- |
| Drawer | 16px edges, 1px line along the top, page behind at 70% black, slides in 250ms |
| Title row | 52px high, title 28px, X 44px. Posts and reports: title 20px |
| Buttons | 48px high, main one full width in the fleet red |
| Tick boxes | 44px rows |
| Confirmations | No red bar beside the text |

## How it is built

- `styles/mixins/_drawer.scss` holds the drawer's shape: panel, dimmed page, title row, X. Every drawer uses it.
- `components/blocks/Dialog.astro` draws nearly every modal (`DialogButton`, and `DialogBase` for alerts, confirmations and the general
  modal), so `styles/components/_drawer.scss` makes all of them drawers under 48rem. Callers don't do anything.
- **The title** is the first heading of the content, wherever the caller put it, including content htmx loads later.
  `helpers/drawer.ts` repeats its words in the title row and hides the heading. A dialog without a heading passes `dialog_title`
  (the finders do). `data-dialog-title` picks another element.
- **The buttons** at the end are found by what they are: a `DialogActions` row, a `FlexInline` with a submit button or one that calls `close_dialog()`,
  `manage-actions`, a membership decision's foot, or a site dialog's actions.
- **The keyboard:** `helpers/drawer.ts` measures it into `--keyboard-height`, and the drawer sits on that.
- `ContentViewer` and `FittingView` are native `<dialog>` elements and use the mixin themselves, at full height. `FittingView` is a
  drawer up to 60rem, where its phone layout starts.
- The Filters sheet ([#3981](https://github.com/minmatarfleet/minmatar.org/issues/3981)) adds a fixed foot (`dialog-foot`) and an action
  beside the X (the `bar` slot) to the same drawer.

## Settled while building

- Swiping down doesn't close a drawer: the content scrolls the same way, so a swipe would close it by accident. The X and the dark area do.
- Submit buttons at the end of a form are red on phones, whatever their desktop colour. A confirmation that destroys nothing stays green.
- The persistent modal ("Your tokens need updating") still ignores a tap on the dark area, as on desktop.

## Checked on the boards

Every drawer sits on the bottom edge, nothing scrolls sideways, and no title is cut off, at 390 x 844. The long form was also checked
at 360 x 560.
