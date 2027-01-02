# Our corporations, simpler: what changed, and what it builds on

Status: approved design, built ([#4282](https://github.com/minmatarfleet/minmatar.org/issues/4282)). The screens are the
images in this folder: captures of a prototype on the site's own code, with the slides' real text from January 2027.

The page was busy again. All 13 logos stood at the bottom at once, each with its timezones, because the row was the only way to compare
corporations. The quiz does that now, so the row only has to move a pilot along.

## What changed

| Part | Today | Design |
| --- | --- | --- |
| Logos | 13 | Five: the open one in the middle, two either side, going round |
| Arrows | Desktop | Desktop and phones |
| Timezones | Under each logo | Once, in white after the open slide's tagline |
| Trial | Under the logo and on the slide | On the slide |
| Take the quiz | On each slide | At the right end of the row |
| Bring your corporation | Associates page | Beside the quiz too, for members |

## Sizes

| Element | Desktop | Phone (890px and under) |
| --- | --- | --- |
| Logo | 56px, the open one 1.45 times that | 37px, the open one 1.45 times that |
| Arrows | On the page's left edge, and after the fifth logo | 44px wide, at the screen's edges |
| Buttons by the row | Grey, 48px high, ending on the page's right edge | Quiz and Learn more side by side, 56px |
| Bring your corporation | The same as the quiz button | 44px line without a box, under the two |
| Slide's own button | Learn more, red, 66px | In the row's buttons |

The row is 23px shorter than today without the timezones, so the limits in
[corporation-slides](../corporation-slides/README.md) still hold. The fullest slide has 79px to the logos at 1280 by 700, and 78px at
390 by 667 with a member's extra line.

## What it builds on

- `CorporationsSlider` holds the row and the buttons. `CorporationLogoRow` with `controls` is the row.
- `CorporationSlideLayout` gets the timezones and loses the quiz button.
- The prototype kept all 13 logos in the page, gave each its place with CSS `order`, and hid those more than two away.

## How it was built

- The row turns by moving logos from one end of the list to the other, not with CSS `order`, so the tab order is the order on screen.
  The logos out of sight are `hidden`. `logo_row_order` in `helpers/corporations/showcase.ts` has the order.
- `is_alliance_member` in `GET /api/users/me/gates` says who gets Bring your corporation.
- The row in the bottom bar of a corporation's own page shows five too. It wasn't drawn.
- Between 891 and 1199px wide the logos are smaller, so both of a member's buttons fit beside them.
