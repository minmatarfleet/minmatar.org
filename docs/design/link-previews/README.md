# Link previews: what a shared link shows

Status: built in [#4025](https://github.com/minmatarfleet/minmatar.org/issues/4025); how it works is in [link-previews.md](../../link-previews.md). The screens are the images in this folder.
Sizes are in pixels on a 1200 by 630 picture.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Home picture | "Faction warfare in EVE Online", then "The fleet never sleeps" | "Where the content is", over a ship blowing up | We fight in faction warfare, but we are a content alliance with campaigns of our own |
| What is on the page | Nothing, then real figures | One small line in words | People want to know what to expect after the click. Figures weren't what was meant |
| Descriptions | One line about the page | What you do there, then what happens next | Written like the bot's "Find your corporation" reply, the best-liked example |
| Corporation pictures | A ship and the name | The corporation's slide: CEO, ships, logo, name, tagline | The slide is already how a corporation introduces itself |
| "EVE Online" | In Google titles only | Also in the line above every Discord title and on the home picture | People outside the game see these links too |

## The picture

| Element | Look |
| --- | --- |
| Logo and "Minmatar Fleet" | Top left at 64, 56. Logo 72, Norwester 44, `--foreground` |
| Page name | Norwester 112, white, bottom left, three lines at most |
| Small line | Montserrat 600, 34, `--foreground`, 52 from the bottom, one line |
| Art | Right side, fading to #0d0d0d under the words |

**A corporation's picture** has the words of its slide on the left and the art on the right, as on a mirrored slide:

- Its logo is 104 high, or 88 when the name takes three lines. The name is 96, or 74 on three lines. The tagline is Norwester 42 in
  `--foreground`, and is left out when there is none.
- The ships are where each slide component's animation ends (`src/components/blocks/*Slide.astro`). Only the CEO is shown, not the co-CEO.
- With no portrait, `frontend/app/public/images/corporations/fleet/ceos.png` with a thin yellow outline, as on the slide.

## Words and art for each page

Art is under `frontend/app/public/images/`.

| Page | Picture | Small line | Title in Discord | Description | Art |
| --- | --- | --- | --- | --- | --- |
| `/` | Where the content is | EVE Online campaigns, fleets and small gangs | Minmatar Fleet | A content-driven alliance in EVE Online, with campaigns, faction warfare and fleets around the clock. Find a corporation and fly with us. | `srp-cover.jpg` |
| `/campaigns/second-providence-war/` | Second Providence War | Battles, sides and how the war is going | Second Providence War | A holy war to dismantle the last Amarrian powerhouse, CVA. See the battles and who is fighting. | `providence-campaign.webp` |
| `/alliance/` | Alliance | Corporations, tribes, values and our story | Minmatar Fleet Alliance | Meet our corporations and tribes. Read our story and what we expect of each other. | `hek-campaign.webp` |
| `/alliance/corporations/` | Our corporations | Who runs them and what they fly | Our corporations | See who runs each corporation, what it flies and when it plays. Apply on the website and a recruiter will reply in Discord. | `ceos.webp` |
| `/alliance/corporations/rattini-tribe/` | Its name | When they fly, ships, how to join | The corporation's name | First sentence of its description. See when they fly, then apply on the website. | the slide |
| `/alliance/corporations/quiz/` | Find your corporation | Four questions, then your match | Find your corporation | Answer four questions and we'll match you with a corporation. Apply on the website and a recruiter will reply in Discord. | `frontend/app/public/images/corporations/quiz/discord.jpg` |
| `/learning/` | Learning Center | Guides to ships, ISK and first fleets | Learning Center | Learn ships, faction warfare and how to make ISK. New to EVE? Start with your first fleet. | `guides-cover.jpg` |
| `/learning/guides/navy-destroyer-metagame/` | Destroyer guide | Fits, roles and 1v1 matchup charts | Destroyer guide | Fits for navy and T1 destroyers in faction warfare. Check the charts to see which 1v1s you win. | `frontend/app/public/images/corporations/l34rn/talwar.png` |
| `/ships/` | Ships | Fits and doctrines | Ships | Find a fit and buy it. Open a doctrine to see what we fly on fleets. | `readiness-cover.jpg` |
| `/ships/fittings/` | Ship fittings | Find a fit and copy it into EVE | Ship fittings | Find a fit for faction warfare, solo or fleets. Copy it straight into EVE. | `fits-cover.jpg` |
| `/ships/doctrines/` | Doctrines | What we fly on fleets | Doctrines | See what we fly on fleets. Open a doctrine for every ship and fit. | `doctrines-cover.jpg` |
| `/ships/doctrines/59-plexing/` | Its name | Every ship and fit you can bring | The doctrine's name, then “doctrine” | Its description. See every ship and fit you can bring. | four of its ships |
| `/fleets/history/1234/` | Fleet | Sign in to see it | Fleet and its number | Sign in with EVE to see this fleet. | `fleets-cover.jpg` |
| `/voice/` | Fleet voice | Sign in, install Mumble, connect | Fleet voice | Sign in with EVE and set up Mumble once. After that you connect in one click. | `comunity-tribe-cover.webp` |
| `/market/` | Market | Buyback, freight and fitted ships | Market | Sell us your ore or get cargo hauled. Buy fitted ships in Amamake. | `market-cover.jpg` |
| `/market/freight/calculator/` | Freight calculator | Pick a route and get a price | Freight calculator | Pick a route and see the price. It costs much less than PushX or Black Frog Freight. | `freight-service-cover.jpg` |
| `/industry/loyalty/` | Loyalty Points | Turn your LP into ISK | Loyalty Points | Enter your LP and see how much ISK you get. We buy Tribal Liberation Force LP. | `loyalty-points-cover.webp` |
| `/industry/` | Industry | Build planner, orders and blueprints | Industry | Plan a build and see what it earns before you start. Or pick up an order the fleet needs. | `industry-tribe-cover.webp` |
| `/universe/` | Universe | Where we live and what we have scanned | Universe | See where we live, what stands in space and what we have scanned. | `home-auga-cover.jpg` |
| `/amamake-market/` | Amamake Economic Report | What sold, what died and what paid | Amamake Economic Report | What sold at the Amamake keepstar in November, and what died in the warzone. See what paid best. | `home-amamake-cover-eve.jpg` |

| Page | Title in Google |
| --- | --- |
| `/` | Minmatar Fleet \| EVE Online alliance |
| `/campaigns/second-providence-war/` | Second Providence War \| EVE Online campaign \| Minmatar Fleet |
| `/alliance/corporations/` | EVE Online corporations recruiting now \| Minmatar Fleet |
| `/alliance/corporations/rattini-tribe/` | Rattini Tribe \| EVE Online corporation \| Minmatar Fleet |
| `/ships/doctrines/59-plexing/` | Plexing doctrine \| EVE Online fleet fits \| Minmatar Fleet |
| `/market/freight/calculator/` | EVE Online freight calculator \| Minmatar Fleet |

Discord cuts a title at 70 bytes and a description at 350, and keeps a preview for about 30 minutes.

## "EVE Online", but not its logo

CCP's [developer license](https://developers.eveonline.com/license-agreement) (7.3) doesn't allow the EVE logo to be combined with other logos or
names without written consent, and it would sit beside ours. The rest of CCP's rules are in
[ccp-third-party-guidelines.md](../../desktop/ccp-third-party-guidelines.md).

## What it built on, and what was missing

- `src/layouts/Viewport.astro` writes the tags, and only uses the large picture when a page passes `meta_image`. `GuestsViewport.astro` has its own
  copy, with no large picture and no site name.
- The title for sharing and the title for Google are one value today. They need to be two.
- A campaign's picture is its cover, from its settings.
- `src/helpers/sitemap_xml.ts` lists pages from `sitemap.json`, the guides, the campaigns and the story chapters written in code. Corporations,
  doctrines, newsletters and campaigns made on the site aren't read.
- Drawing the pictures on the server may be a new pattern for `docs/architecture/patterns.md`.
