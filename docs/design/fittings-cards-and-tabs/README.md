# Fittings cards and tabs: what changed, and how it is built up

Status: built ([#4046](https://github.com/minmatarfleet/minmatar.org/issues/4046)). The screens are
the images in this folder. They are captures of a prototype on the site's own code, with real fits. It changes the list designed in
[fittings-page](../fittings-page/README.md); the viewer and a fit's own page stay as they are.

## What changed between the first boards and the approved ones

| Part | Today | First boards | Approved | Why |
| --- | --- | --- | --- | --- |
| Tabs | Nine, in Montserrat | Nine, in the shared style | Solo, Small gang, Fleets, Capitals, and More for the other five | All nine fit, but that is too much to choose from |
| Opening a fit | View on each card | A gold caret, 14px | The site's white caret, 12px | It has to match the other cards |
| Download | A menu between title and search | The same | An icon after share | It needed a better place, and share already had one |

## Structure

- **Tabs:** an area picked from More takes the place just before More, as `SectionTabs` does with any open tab that doesn't fit. On a
  phone, Faction warfare moves Fleets and Capitals into More while it is open.
- **First visit:** the pictures are in the same order, five on the first row.
- **Card:** the whole card is the link. No View, Copy or Share.
- **Download:** the same menu as today, headed "Download for pyfa and EVE" because the icon has no words. On desktop it opens to the
  right of the icon, so the title stays in view.
- **Search:** no tab looks open, because a search covers every area. Today the last one still does, which is a bug.

## Style

| Element | Look |
| --- | --- |
| Tabs | `SectionTabs` with nothing changed: the page's own tab font goes |
| Under the tabs | `--page-content-gap` (24) |
| Caret | `CaretIcon`, 12 by 8, turned to the right, `--highlight`, centred on the card, 17 from its edge |
| Card under the pointer | `--border-color-hover` |
| Card with keyboard focus | A 2px `--fleet-yellow` outline around the whole card |
| Download icon | As share: `--space-s`, `--tab-color`, raised, `--space-2xs` after it, 44 to tap |

## What the site has to build on, and what it lacks

- **More only fills when tabs don't fit** (`section_tabs_overflow`). It needs an option on a tab to always go there, which changes a
  shared component. The person's justification is in the issue.
- **`FITTING_AREAS`** in `frontend/app/src/helpers/fitting_browse.ts` sets the order of the tabs. (The first-visit pictures are gone: the page opens on Solo.)
- **The small `Button` scales its icon to 85%,** so a caret inside `FittingViewLink` comes out at 10px unless that is undone.
- **Download fits in `PageTitle`'s `marks` slot,** and a `Dropdown` with an icon as its button does the rest. There is no download icon
  yet.
- **Tests that look for the words:** `FittingBrowser` and `FittingDownload` stories, and
  `frontend/app/testing/e2e/specs/fittings_page.e2e.mjs`. "View" (`fittings.view`) is unused afterwards.
- **Left for [#4007](https://github.com/minmatarfleet/minmatar.org/issues/4007):** search on the first line of the list, and the
  16px page edge on phones.
