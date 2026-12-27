# Share and page headers: what changed, and how it is built up

Status: built, except the pages #4007 still moves to the shared header ([#3979](https://github.com/minmatarfleet/minmatar.org/issues/3979)). The screens are
the images in this folder, with made-up pilots and numbers. Sizes are measured on the boards, in pixels: use the nearest
token, not the number.

It changes one part of `docs/design/page-header/` (#3619): there is no toolbar to the right of the tabs any more.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Share | A boxed icon button at the top right of the header | A small icon raised at the end of the title, no box | Pages don't share one layout, so there is no fixed place for a button. Every page has a title |
| What the link does | Copied the address with the pilot's code | The same, and every view is counted under the page's own name | The code was in the link, but many pages recorded nothing |
| Referrals tab | Not drawn | One list: page, type, views | It is where a pilot sees what their links did |
| Code to copy, list of guides | Kept | Gone | The icon does both jobs |

## Structure

**Title row.** Title, share icon, then at the far right one red button with at most one grey beside it.

**Tab row.** Only tabs, with the gear last. Nothing sits between the title and the tabs, or beside the tabs.

**First line of the list.** Search, filters and view switches.

**Foot of the page.** Tools few people need: CSV, Manage structures, Edit, Rebuild, Delete, links to other sites.

| Desktop | Phone |
| --- | --- |
| Main button at the right of the title | The bar at the bottom |
| Share copies the link and says "Link copied" | Share opens the phone's share sheet |
| A referral's type has a column | The type goes under the page's name |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Share icon | 24 (0.38em of the title, from 16 to 24) | 16 |
| Gap from the last letter | 14 (0.22em) | 9 |
| Below the top of the line | 0.2em | 0.2em |
| Tap area | 44 high | 44 high |
| Header buttons | 48 high | 48 high, in the bar |
| Title to tabs | 20 | 20 |
| Tabs to content (fleet tabs) | 24 | 24 |
| Page edge | Column of 72rem, was 70rem | 16, was 9 |

The icon sits inside the `h1`, joined to the last word with a no-break character (U+2060), so a wrapped title never leaves it
alone on a line. It was tested on 65 title lengths at both widths.

## What the site has to build on, and what it lacks

- **Title:** `PageTitle` is on nearly every page, so the icon goes there once. A page with two titles shows it on the first.
  The corporation page has its own header (`CorporationDetailHero`) and still needs it.
- **Link:** `PageShare` adds the code to the address and keeps the page's other settings.
- **Counting:** `check_referral_url` records each page people can share under its own name (`helpers/share_pages.ts`). Other
  pages still count as their section, as every page did before.
- **Storage:** `ReferralClick` can be reused. Its `page` field holds a sitemap slug or an address, up to 255
  characters; `backend/referrals/pages.py` adds the name and type.
- **Names:** a page's name can say something its viewers aren't allowed to see any more. Check access before showing it.
- **Shared parts:** the change touches `PageTitle`, `PageHeading`, `SectionTabs` and a width token, so a person has to write the
  justification.
- **Not tried:** the share sheet on a real phone.
