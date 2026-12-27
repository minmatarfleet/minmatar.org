# Guide covers: what changed, and the rule they follow

Status: built ([#4048](https://github.com/minmatarfleet/minmatar.org/issues/4048)). The screens are the images in this folder. Sizes are
measured on the boards at 1440 and 390, in pixels: use the nearest token, not the number.

## What production had before

- `src/data/guides/covers.ts` gives several guides the same picture. The six ship guides set theirs in `src/data/<guide>/content.ts`.
- `GuideCard` draws every cover at 40% brightness with a dark layer on top. `GuideTile` darkens the whole tile.
- Nothing says what a cover should look like: Foundations › Imagery lists the files, and no check looks at a picture.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Color | A different bright sky for each guide | Three skies, taken from Mim's covers | The bright set had drifted from the site's original style |
| What makes a guide different | Its color | Its subject | The set stays one set |
| The ISK Ladder | A picture that didn't say ISK | Gold bars that rise, a bigger ship on each | It has to say the topic without the title |
| Record a Fight | A portrait | A ship in a camera frame with a record dot | A face says nothing about recording |
| Utility | A drawing that looked odd in the set | Mim's hacking network with a wrench | Existing art fits the set better than a new drawing |
| Cruiser Guide | Another cruiser | A brown Stabber on the rust sky | Not liked |
| Overview guides | Cards like the rest | A full row on desktop | They are where a category starts |
| Subcapital Basics | A cover for a guide not written | Gone, with its entry | It was only ever "coming soon" |

## The rule for a cover

1. **One of three skies.** Rust (`fitting-cover.jpg`), amber (`character-info-amarr-cover.jpg`) or night blue
   (`character-info-caldari-cover.jpg`). No purple, green or pink skies.
2. **One clear subject on the right,** dark on the left for the title. No screenshots or small text.
3. **The page shades only behind the name.** It doesn't dim the picture.
4. **It passes the check below.**

## The check

Shrink the picture to fit 200 by 200 and read each pixel as hue, saturation and value. Color is saturation times value, from 0 to 1.

| Measure | How | Limit |
| --- | --- | --- |
| Strength of color | Mean color over the picture | 0.30 |
| Brightness | Mean value over the picture | 0.48 |
| Color outside the skies | Mean over the picture of color, counting only hues outside 340 to 55 and 185 to 240 degrees | 0.03 |

72 of 85 of Mim's own covers pass, and all 48 new ones do. The first, brighter set failed 18 of 49. Older covers that fail go on a list
that can only get shorter, like `type_check_baseline.json`. The check doesn't see composition, so the usability review asks about rule 2.

The limits and the measuring are in `frontend/app/rust/foundations/cover_rule.ts`, which Foundations › Covers shows. The check is
`testing/conventions/covers.test.ts` and its list `cover_baseline.json`. It reads every `-cover` picture in `public/images` and all of
`public/images/guides/covers`, and skips the `-990` crops.

## A cover for a new guide

Save it as `public/images/guides/covers/<slug>.webp` and its small copy as `public/images/guides/tiles/<slug>.webp`. The build fails
until both are there. Then draw the picture its link shows (`docs/link-previews.md`).

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Cover file | 1600 by 800, and a tile of 800 by 400 | The same |
| Crop | `object-position: 66% 42%`, so the subject stays when the tile is narrower | The same |
| Shade on a tile | Up from the bottom: 88%, 62% at a quarter of the height, none above two thirds | The same |
| Shade on a card | None, the words are under the picture | The same |
| Full row card | 1152 by 320. The picture fills the right 64% and fades into the panel, the words take the left 44% | A normal card |
| Full row title | `--step-2` | As the other cards |

A full row card can follow an odd number of cards. The grid flows densely, so the next card fills the gap.

## How it was built

- **Full row:** a `full_row` field on the guide in `src/data/guides/index.ts`.
- **Five covers are not the prototype's.** The Golem, Hawk, Nergal, Stormbringer and Rook covers were drawn again from the 1024 wide
  ship renders on `images.evetech.net`, in the same colors. The prototype's Stormbringer was a Thunderchild.
- **Ship guides use their covers on tiles** too, so `GuideTile` no longer has a version with a ship beside a dark half.
  Fleet roles still show a ship render, shaded all over, because a render isn't drawn for a title.
- **Subcapital Basics** is gone from `index.ts`. `sitemap_xml.test.ts` still names its address as one that must not be listed.
