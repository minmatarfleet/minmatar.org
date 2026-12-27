# Page previews on phones: what changes, and what it builds on

Status: built ([#3991](https://github.com/minmatarfleet/minmatar.org/issues/3991)). The screens are the images in this folder: the site's own pages with a prototype
on top. The reports and the newsletter show what the site already publishes. The posts, the quiet month and the fitting are made up,
and portraits and some logos are stand-ins.

A page preview is a report, newsletter, guide or post opened over the page you are on. It sits in the tall phone drawer
([phone-drawers](../phone-drawers/README.md)). This design is about what is inside it, plus one icon on every size of screen.

## What is wrong today

| Page | Length at 390 x 844 |
| --- | --- |
| Frontline report | about 23 screens |
| Economic report | about 15 |
| Newsletter | about 14 |
| A long guide | about 13 |

Titles are cut off to make room for "Open full page", tables scroll sideways, and boxes inside boxes take the width.

## Open full page is an icon

- `ExternalPageIcon`, directly left of the X, replaces the words on phones and on desktop. Its label for screen readers stays "Open full page".
- Every pop-up whose content has its own page gets it. That adds fittings, which have no link to their page today.
- 44px target, on the same centre line as the X.

## Structure on a phone

- **Reports are tabs** that stay under the title. Each tab is one or two screens.
  - Frontline: Overview, Systems, Pilots, Ships, Groups.
  - Economic: Overview, Items sold, Sold vs lost.
- **Overview** opens with the report's own headline (`who_won`, in the data today but never shown), then three figures in one line. The
  story shows its first paragraph and folds the rest. How the numbers are made folds at the end.
- **Economic, Items sold** joins "Top items" and "All items" into one list with a class picker and a search.
- **Newsletter:** the video and the first story are open. The other sections are closed rows, one open at a time, and the open one's title
  stays in view.
- **Guides:** the introduction, then every section as a closed row. The rows are the contents list.
- **Video and poster** drawers are only as tall as their content.
- **A month with nothing to tell** leaves the story out.

Left out on phones: the focus story card, enlisted pilots, ships lost, most changes against last month, NEW tags, guide cards, and
"Ships destroyed by system" in the economic report (the Frontline report has it). They stay on desktop.

## Style

| Element | Look |
| --- | --- |
| Edges | 16px, pictures run to both edges |
| Sections | 32px apart, no boxes |
| Title | 20px, up to two lines |
| Rows | 44px or more, a thin line between them |
| Tables | No box, and they fit 390px without scrolling sideways |
| Buttons | One red one at most. The rest are rows with an arrow |

## What it builds on

- `components/blocks/ContentViewer.astro` holds the title row and "Open full page" (`content_viewer.open_page`).
- `pages/partials/content_viewer_component.astro` maps each page to its body: `WarzoneReportIssue`, `AmamakeMarketReportIssue`,
  `NewsletterIssue`, `ViewerGuideBody`, `ViewerPostBody` and `AllianceValues`. The full pages of the reports and the newsletter draw the
  same bodies, so they get this layout on phones too.
- `components/blocks/FittingView.astro` gets the icon. `fitting_view_component.astro` already has the address (`page_url`).
- A link to a section of a report or guide has to open its tab or row.
- The Rat Chronicle isn't redrawn: nobody opened it on a phone in the 30 days before the design.

## How it is built

- **Reports** have a phone version beside the desktop one: `warzone/WarzoneReportPhone.astro` and
  `amamake-market/AmamakeMarketReportPhone.astro`, in the shared frame `reports/PhoneReport.astro` (the site's `SectionTabs`, stuck under
  the title). Under 48rem the frame shows and `.report-desktop` hides. Both read the issue's data, so a new month needs nothing extra.
- **Items sold** is `partials/amamake_market_phone_items_component`: class, search and "Show more". It loads when its tab opens.
- **The newsletter and guides** are the same markup on every screen. A section marked `data-fold` is a closed row under 48rem
  (`styles/components/_phone-fold.scss`) and a plain section above it, or without scripts. Guides get the marks from
  `wrapMarkdownSectionsInPanels(html, { folds: true })`, in previews only: a guide's own page is unchanged.
- **Section links** go through `helpers/page_sections.ts`, which opens the tab, row or folded text the section is in. A phone copy of a
  section names the ids it stands for in `data-section`.
- **Opening a preview** sends `page_preview_opened` with `source` and `path` to PostHog, once per page opened. Before this, only the partial's requests
  could be counted.

## Settled while building

- The tabs look like the rest of the site's (capitals, a red line), not like the boards.
- The story's picture keeps its caption, which credits its maker.
- On a report's or the newsletter's own page the open title sits under the phone's top bar when that shows.

## Checked on the boards

At 390 x 844 and 360 x 560: nothing scrolls sideways and no name is cut off. Left edges, right edges, section gaps and row centre lines
were measured with a script.
