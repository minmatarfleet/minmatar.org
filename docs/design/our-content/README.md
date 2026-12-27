# Our content: what changes, and what it builds on

Status: built ([#4019](https://github.com/minmatarfleet/minmatar.org/issues/4019)). The screens are the images in this folder. The posts and reports in them are ones
the site already shows to everyone. About 20 older posts are missing from the drawings, and a few pictures look soft, because of how they
were copied. The pilot in the signed-in screens is made up.

A pilot comes here to see what the alliance made lately, and to browse one kind of it.

## What was wrong before

The page was about 14 rows that slide sideways, one per series, 7,738px tall on desktop. The newest video was about 5,000px down. Posters
were cropped to one card shape, and the report cards said a month and an ISK figure, not what happened.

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

## How it is built

- **Pages:** `/alliance/content/` is Latest and `/alliance/content/<tab>/` the rest, all drawn by `our_content/OurContentPage.astro`.
  Posts are drawn with the page when they are cached; otherwise the page comes first and `partials/our_content_component` follows.
- **Which tab:** `content_cards()` in `helpers/our_content.ts` sorts posts by tag, and by title where the tag doesn't say it. It drops
  copies and the monthly reports' own Reddit posts, and writes the titles: series names, "AAR:" and "(Reddit)" go, and a title in
  capitals becomes a sentence. `NAMES` lists the names that keep their capitals; add new ones there.
- **A new series** is one entry in `CONTENT_SERIES`: its tag, its tab and a white logo in `public/images/content-series/`.
- **Reports** come from `src/data` (`helpers/content_reports.ts`), so a new issue appears by itself. A newsletter issue needs a
  `headline`.
- **Picture sizes:** `measure_post_covers` (`backend/posts/tasks.py`, every 10 minutes) reads the size of a post's first picture and
  stores it on the post; the list endpoint sends it as `image_width` and `image_height`. `wall_rows()` fills rows with them on the
  server, so nothing jumps. A picture not measured yet takes the space of a tall poster.
- **Previous and next:** the list has `data-viewer-list`, which gives the site's viewer its arrows. They keep one place, beside the
  widest post, instead of moving with each poster's width, so they can be pressed again and again.
- **Old addresses:** a tag's page (`/alliance/content/Frontlines/`) redirects, and a `#` address opens its tab (`helpers/content_hub.ts`).
- A dispatch shows its first picture. Several that open with the same campaign banner look alike; the drawings used the second one.
