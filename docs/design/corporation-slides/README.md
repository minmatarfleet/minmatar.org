# Corporation slides: what changed, and how they are built up

Status: approved design, built ([#4064](https://github.com/minmatarfleet/minmatar.org/issues/4064)). The screens are
the images in this folder: captures of a prototype on the site's own code, with the slides' real text from December 2026.

The ask was to limit the description so nothing runs into the row of logos. A shorter description alone didn't do it. In a 1280 by
700 window all 13 slides ran under the row, three of them with no description at all.

## The limits

| Part | Limit | Why |
| --- | --- | --- |
| Description | 160 characters, whole sentences | Four lines beside the art. Usually one full sentence, or two to four short ones |
| Name | Two lines, letters sized to the longer line | "Minmatar Extraction Company" took three lines at full size |
| Name, logo, gaps | Also a share of the window's height | A laptop's window is about 700px tall, not 900 |
| Logo | Hidden under 680px tall | The same logo is lit in the row below |
| Buttons | One line, narrower padding first | "View associates corporations" pushed the quiz button to a second line |

The headline field in the edit form has the same limit, so leaders choose their own line. The slide shortens the older, longer ones.

## Sizes

| Element | Desktop | Phone (890px and under) |
| --- | --- | --- |
| Name | the smallest of `--step-5` (`--step-4` under 1200px), 9.5% of the window's height, and what fits two lines | the same, on `--step-4` |
| Art | `66svh` wide | `44svh`, less in windows under 700px tall |
| Logo | the smaller of `--space-3xl` and 12% of the height | not shown |
| Gaps between parts | the smaller of `--space-s` and 2% of the height | `--space-xs` |
| Slide | centred in the space above the logos | starts at the top |
| Deployment Update | its own strip under the logos, `--bottom-bar-height` tall | the same, under the two buttons |

With the strip in the dock, the page has nothing left to scroll. The dark fade behind the logos is only for windows too short for any
slide: under 560px tall, or 640px on phones.

## What it builds on

- `CorporationSlideLayout` has every size above, so each corporation's own slide keeps its art as it is.
- `CorporationsSlider` holds the row of logos and the strip.
- `slide_text` in `helpers/corporations/showcase.ts` picks the text.
- `testing/e2e/specs/corporation_logo_row.e2e.mjs` measures every slide in six window sizes.
- The fullest slide (Every Little Helps.) has 18px between its buttons and the logos at 1280 by 700. Measure that one first.
