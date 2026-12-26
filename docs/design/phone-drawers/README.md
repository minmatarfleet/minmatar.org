# Bottom drawers on phones: what changes, and what it builds on

Status: approved design, not built yet ([#3987](https://github.com/minmatarfleet/minmatar.org/issues/3987)). The screens are the
images in this folder: the site's own pages with a prototype style on top, and made-up data. "Freight systems" in
`production.webp` is the live site. Desktop stays as it is.

The rule: on a phone, every modal slides up from the bottom edge.

## What is wrong today

| Part | Today, at 390 x 844 |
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

## What it builds on

- `components/blocks/Dialog.astro` draws nearly every modal: 82 files use it through `DialogButton`, 15 directly, and 3 through
  `DialogBase` (alert, confirm and the general modal). Changing it for phones reaches all of them.
- 23 of the `DialogButton` files use its `header` slot. The other 59 put the title inside the content, and it has to move to the shared
  title row.
- `ContentViewer` and `FittingView` are native `<dialog>` elements with their own styles, so they change separately.
- The approved Filters sheet (#3981) is the same drawer with a fixed foot. Build one part for both.
- `Dialog`, `DialogBase` and `DialogButton` are shared, so the pull request needs a person's justification.
- Leave room for the phone's home bar: `env(safe-area-inset-bottom)` under the last button.

## Checked on the boards

Every drawer sits on the bottom edge, nothing scrolls sideways, and no title is cut off, at 390 x 844. The long form was also checked
at 360 x 560.
