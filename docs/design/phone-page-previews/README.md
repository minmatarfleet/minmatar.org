# Page previews on phones: what changes, and what it builds on

Status: approved design, not built yet ([#3991](https://github.com/minmatarfleet/minmatar.org/issues/3991)). The screens are the images in this folder: the site's own pages with a prototype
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

- `components/blocks/ContentViewer.astro` holds the title row and the words "Open full page" (`content_viewer.open_page`).
- `pages/partials/content_viewer_component.astro` maps each page to its body: `WarzoneReportIssue`, `AmamakeMarketReportIssue`,
  `NewsletterIssue`, `ViewerGuideBody`, `ViewerPostBody` and `AllianceValues`. The full pages of the reports and the newsletter draw the
  same bodies, so they get this layout on phones too.
- `components/blocks/FittingView.astro` gets the icon. `fitting_view_component.astro` already has the address (`page_url`).
- A link to a section of a report or guide has to open its tab or row.
- The Rat Chronicle isn't redrawn: nobody opened it on a phone in the 30 days before the design.

## Checked on the boards

At 390 x 844 and 360 x 560: nothing scrolls sideways and no name is cut off. Left edges, right edges, section gaps and row centre lines
were measured with a script.
