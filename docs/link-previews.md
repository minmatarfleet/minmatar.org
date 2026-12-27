# Link previews and the sitemap

What Discord, Reddit and Google show for a link to the site, and which pages Google is told about. The approved design is in
[design/link-previews/README.md](design/link-previews/README.md) (#4025).

## Words and picture

`Viewport.astro` and `GuestsViewport.astro` hand the page to `share_tags` (`frontend/app/src/helpers/link_preview.ts`), and `ShareTags.astro`
writes the tags. For each value, the first that exists wins:

| Value | From |
| --- | --- |
| Title in Discord | the page's `share_title`; `link_preview.<key>.title` in `ui.ts`; the guide's name; the page's title without our name |
| Description | `link_preview.<key>.description`; the page's `meta_description` |
| Title in Google | `link_preview.<key>.google`; the page's title |
| Picture | the one made for this corporation, doctrine or campaign; its ready-made one; the page's `meta_image`; the ready-made one of the nearest page above it; the home page's |

The words of our own pages are in `frontend/app/src/data/link_previews.ts` and the `link_preview.*` strings. The sign-in screen passes
`share_path`, so a link to a page that needs a sign-in shows that page. A fleet never says more than its number.

## Pictures

Every picture is 1200 by 630 and comes from one template, `draw_link_picture` (`frontend/app/src/helpers/link_picture.ts`).

The pictures are files in `frontend/app/public/images/link-previews/`: our own pages, the guides and the past campaigns. After changing a name, a
small line or a cover, or adding a guide, draw them again (a test fails while one is missing):

```bash
cd frontend/app && node scripts/link_preview_pictures.mjs                    # all of them
cd frontend/app && node scripts/link_preview_pictures.mjs guides/bookmarks   # one
```

Every corporation, doctrine and campaign has its own picture in the same folder, made in one go from what the live site says about them. Nothing draws
a picture when a link is opened. After one is added or renamed, or a corporation's slide or tagline changes, make them again and commit the files:

```bash
cd frontend/app && node scripts/link_preview_item_pictures.mjs                 # all of them
cd frontend/app && node scripts/link_preview_item_pictures.mjs corporations    # one kind
cd frontend/app && node scripts/link_preview_item_pictures.mjs doctrines/13    # one
```

The script lists what it made in `frontend/app/src/json/item_link_pictures.json`. One that isn't there, or was renamed since, is safe to leave: a
corporation or a doctrine borrows the picture of the page above it, and a campaign shows its cover.

The fonts are `.ttf` copies in `frontend/app/public/fonts/`, because the text renderer can't read `.woff2`.

## The sitemap

`/sitemap-pages.xml` (`frontend/app/src/helpers/sitemap_xml.ts`) lists the public pages of `sitemap.json`, the guides, past campaigns, story chapters
and newsletters. Corporations on Our corporations, doctrines and every campaign that isn't undisclosed or a draft
(`GET /api/campaigns/disclosed`) add themselves. `"sitemap": false` in `sitemap.json` keeps out a page that only redirects or needs a sign-in.
