# Art, backgrounds and motion on the main pages

Status: approved (#4177). The covers, the menu pages, the Fittings list and the solid grey button in
`PageHeading` are built; the fit page has its nebula, and its 3D ship is not built yet. Pilots, fleets and numbers on the screens are made up.

The shared layouts made pages easier to use and took most of their art away. This brings the art, the backgrounds and some motion back,
and leaves the layouts, tabs, search, buttons and words where they are.

**Fittings**

![Fittings today and proposed, a search, and both on a phone](fittings.webp)

**One fit**

![The page for one fit today and proposed, opened over the list, on a wide screen and on phones](fit.webp)

**Menu pages**

![Ships, Industry, Alliance, Market and Tools, today and proposed, on desktop and on a phone](menus.webp)

**The shared header**

![Fleets, Universe and Loyalty Points, today and proposed, on desktop and on a phone](header.webp)

## What was lost, and what comes back

| Page | What went, and where | What comes back |
| --- | --- | --- |
| Fittings | Large ship cards became rows 88px high (#3873, #4078). Pictures went from 63% to 12% of the first desktop screen | Cards of ship art, four in a row |
| One fit | The 3D ship and the full-screen red nebula (#4085). The approved boards still had the nebula, but no text said so | Both, with the new ring on top |
| Menu pages | Picture tiles became dimmed cards, and pages shared a background (#3770) | Art fills the card, and each page has its own background |
| Every page with a cover | Content moved over the brightest part of the picture (#4060) | A cover as wide as the page, dark behind the title |

## Sizes and style

| Part | Desktop | Phone |
| --- | --- | --- |
| Cover | Full width, height the smaller of 74vh and 656, solid for the first quarter and then fading out. 68% opacity. Black over it, 75% on the left and behind the tabs, then down to 8% on the right | 384 high, an even 60% black over it |
| Cover on a fit | The whole screen, 80% opacity, no fade | The same |
| Fitting card | 3:2, four in a row, three from 769 to 1120 wide. Style in yellow above the name, name in Norwester 20 | 4:3, two in a row, name 16. The last card of an odd New player friendly group takes the full width |
| Fitting ring | The ship is 60% of the ring. The band is 55% black, so the nebula shows through | The same |
| Menu cards | Two in a row: 36vh, from 240 to 352. Three in a row: 30vh, from 208 to 304. One row of three: 68vh, from 352 to 640 | 108 high, or 208 on a page with three cards |

Sizes are in pixels: use the nearest token. Text on a picture sits on a dark fade that covers the lower part of the card. All new text
measured at least 4.5 to 1 on the pictures shown, or 3 to 1 when large.

The covers were drawn with 45% black on phones and nothing extra behind the tabs. Our content, Loyalty Points and Universe have bright
pictures there, and their tabs measured down to 3.1 to 1, so the build is a little darker.

**Backgrounds**

| Page | Picture | Loop |
| --- | --- | --- |
| Fit page and its pop-up | `fitting-cover.jpg` | |
| Ships | `fits-cover.jpg` | |
| Industry | `industry-cover.jpg` | |
| Alliance | `home-auga-cover.jpg`, also until the loop starts | `militia-loop.webm`, 0.5 MB |
| Market | `home-jita-cover.jpg`, also until the loop starts | `jita-loop.webm`, 1.2 MB |
| Tools | Its purple one, as today | |

All of them are already in `frontend/app/public/`.

## Motion

- Covers drift over 60 seconds: 6% larger and 1% to the left, and back.
- A card's picture grows by 8% on Fittings and 6% on the menu pages while it is pointed at, over 600ms.
- The 3D ship turns slowly and can be dragged, on large screens only. Phones, slower computers and ships without a model get the
  cut-out picture that is there today.
- Phones get still pictures and never load a loop.
- With reduced motion, nothing moves.

## What it builds on

- `PageCover` (about 140 pages use a cover, so look at one page of each layout), `PageHeading` (the grey button gets a solid fill so the
  cover doesn't show through it), `LandingCards` and the brightness of each picture in `helpers/landing_cards.ts`.
- `FittingBrowser` and `FittingBrowseCard`. Main has since dropped the area tiles and set the search box as wide as one card (#4171).
  With four columns, `--fitting-columns` becomes 4.
- `FittingRing` and `FittingView`. The old 3D page is `FittingCustom.astro` before #4085: it loads models from
  `estamelgg.github.io/EVE_Model_Gallery`.
- `PageHeading` and `FittingView` are listed in `rust/library.ts`, so the build needs a person's justification.

## Not settled

- **Fits on the first screen:** 12, down from 18. Five smaller cards in a row is the middle ground.
- **Loops:** only Alliance and Market have one.
- **The 3D ship** was only drawn as a still picture. Look at how it turns, what it weighs and whether the ring stays readable.
