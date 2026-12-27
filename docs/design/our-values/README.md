# Our values: what changed, and how it is built up

Status: approved and built ([#4029](https://github.com/minmatarfleet/minmatar.org/issues/4029)). The screens are the images in this folder, captured
from a prototype on the site's own code. The six new drawings are in `sneaks/`; the site serves them from
`public/images/sneak/values/`.

The page went from about 570 words to seven cards. Three looks were drawn: cards with Sneak, EVE posters, and type only. Sneak was
the one taken further.

## The words

| Card | Text | Sneak | Ground |
| --- | --- | --- | --- |
| We like the game | High-sec, null-sec, all of it. We're an alliance that happens to do faction warfare. | On the duck (`/images/sneak/duck.webp`, already on the site) | Red |
| We respect everyone | On the other side of every screen is another person. | Waves at another rat on a monitor (`respect.svg`) | Cream |
| We support ourselves | Make your own ISK, fit your own ships, get back on grid after a loss. New to this? Ask. | Thumbs up beside the ship he is building (`ourselves.svg`) | Red |
| We support each other | Lost your hull? Stuck? Having a bad week? No rat left behind. | Hands a ship to a rat in a pod (`each.svg`) | Cream |
| We keep it cool | Things getting heated? Walk away. | The Fonz, hands in pockets, walks away from a "!!" (`cool.svg`) | Red |
| We adapt fast | Our goals change often. Expect to train for a new ship now and then. | Runs with skill books (`adapt.svg`) | Cream |
| We create content | 50% ISK efficiency isn't a bug, it's by design. | Cheers beside his burning wreck (`content.svg`) | Red |

Under the cards, "We don't tolerate":

- Racism, exclusion or other offensive behaviour
- Awoxing, undercutting or other slights against our own
- Spoiling someone else's game. It's a one-way ticket out.

The page ends with "Don't just bring a ship to grid, bring class."

"Cool" keeps its hidden link, underlined in the heading.

Gone: the introduction, the reading percentage, ways to make ISK, "respect the content", reading the MOTD, "Questions? Ask HR."
and "Fly safe, but not too safe".

## Sizes

| | Desktop | Phone |
| --- | --- | --- |
| Column | 1152px | Full width, 16px edges |
| First card | 1152 x 340, 80px heading, Sneak 312px high | The same as the others |
| Other cards | Three across, 368 x 440, 24px gaps | One across, 358 x 196, 12px gaps |
| Heading and text | 32px, then 16px on 24px lines | 26px, then 15px on 21px lines |
| Picture | On the card's bottom edge, 336px wide in a 264px area | On the right, 156px wide |

Red is fleet red `#b53620` with white text. Cream is `#f1d9a0` with `#1b1210` text. The two
alternate in reading order.

The pop-up is 896px wide with two columns on desktop, and the full-height bottom drawer on phones.

## Drawing Sneak

- Thin black line arms and legs, a plain grey body, the fleet cap, pink ears and tail.
- One idea and at most two props. No shading and no thick sleeves.
- The Fonz is the one without the cap: hair, leather jacket and white T-shirt.
- The drawings are vectors. They stand on the bottom edge of their file, so they can sit on the card's edge.

## The Alliance page

These cards keep EVE art. Our values uses `/images/warzone-cover.jpg` (the raised fist) in place of a market chart. Our story uses
`/images/readiness-cover.jpg` at 65% brightness, so it matches the cards beside it.

## How it is built

- `components/blocks/AllianceValues.astro` is the cards, the rules and the closing line. The page
  (`pages/alliance/values.astro`, a `PageLayout`) and the pop-up both show it, so its columns follow the width it is given, not the
  screen: three across from 60rem, two from 46rem, rows below that.
- `data/alliance_values.ts` lists the values with their drawings. The words are `alliance.values.*` in `i18n/ui.ts`.
- `helpers/landing_cards.ts` has the two pictures of the Alliance page.
- Reading progress under `alliance/values` stays, without the percentage or the "Mark as read" button on the page. Changing the
  words starts it again.
- The address stays: the application form, the Discord bot, the terms and the Learning Center link to it.
- The share icon is from [share-and-headers](../share-and-headers/README.md) (#3979), and the drawer from
  [phone-drawers](../phone-drawers/README.md) (#3987).
