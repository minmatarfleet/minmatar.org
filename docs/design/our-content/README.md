# Our content: what changes, and what it builds on

Status: approved design, not built yet ([#4019](https://github.com/minmatarfleet/minmatar.org/issues/4019)). The screens are the images in this folder. The posts and reports in them are ones
the site already shows to everyone. About 20 older posts are missing from the drawings, and a few pictures look soft, because of how they
were copied. The pilot in the signed-in screens is made up.

A pilot comes here to see what the alliance made lately, and to browse one kind of it.

## What is wrong today

The page is about 14 rows that slide sideways, one per series, 7,738px tall on desktop. The newest video is about 5,000px down. Posters
are cropped to one card shape, and the report cards say a month and an ISK figure, not what happened.

## Structure

| Tab | What is on it |
| --- | --- |
| Latest | Newest video beside the newest poster, three dispatches, a wall of posters and papers, the newest reports, both banners |
| Videos | The COPE, Metro Daily News and the rest in one list, newest first, with the two series' logos as filters |
| Posters | Whole pictures, by year |
| Dispatches | Write-ups, newest first |
| Reports | Campaigns, then one row a month: Minmatar and Amarr, Gallente and Caldari, Amamake market, Newsletter |
| Newspapers | Metropolis and Frontlines by year, with their logos as filters |
| Comics | Rust and Blood, then The Waifu Wars, in reading order |

- **Create post** (red) and **Submit media** (grey) are level with the title, and in the bottom bar on phones. Only people who can use
  them see them.
- **Foot links:** Guides for everyone. My posts, Trash and Connected accounts for people who can post.
- **Opening** a post uses the site's viewer over the list, with previous and next on desktop and a bottom drawer on phones.
- **Cut:** intro lines under headings, the guides row, the "Recent events" ticker, "(Reddit)" copies, and "AAR:" and series names in
  titles on the cards.

## Style

It follows the List layout in [page-layouts](../page-layouts/README.md): title, tabs and gaps are the ones there.

| Element | Desktop | Phone |
| --- | --- | --- |
| Lead | Video 16:9 and poster at one height, 32 apart | Video from edge to edge. The poster moves into the wall |
| Card grid | Three across, 24 apart, 32 between rows | A 144px picture with the title beside it. The first is full width |
| Wall | Rows about 300 high, 12 apart, pictures uncropped | Rows about 210 high, 8 apart |
| Papers and comics | Five across | Two across |
| Between sections | 48 | 32 |
| Report month | A row with four columns | The month, then each report under its name |

A poster has no words until the pointer is over it, then its title and date. On a phone the title is in the drawer.

## What the site has to build on, and what it lacks

- `pages/alliance/content.astro` draws the page, and `PropagandaReels` picks the posts by tag (`Propaganda`, `Metropolis`, `Frontlines`,
  `Dispatches`, `Metro Daily News`, `The Cope`, `Videos`, `Rust and Blood`, `Waifu Wars`). The same tags fill the tabs.
- `dedupe_posts` and `drop_shown_posts` (`helpers/landing`) already leave out the repeats.
- `ContentViewer` opens a post over the page. It has no previous and next.
- **Picture sizes:** a wall of uncropped pictures needs each one's width and height before it loads, or the rows jump. `EvePostImage`
  stores neither.
- **Report headlines:** the Frontline reports have `who_won`. The newsletter has no single line like it, so each issue needs one.
- **Old links:** other pages link to `#WarzoneReports`, and each series has its own `#` address. They have to open the right tab.
- `propaganda_tabs` (All posts, My posts, Trash) is replaced by the new tabs and the foot links.
