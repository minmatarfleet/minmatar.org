# Doctrines list in tabs: what changes, and what it builds on

Status: approved, not built yet ([#4280](https://github.com/minmatarfleet/minmatar.org/issues/4280)). The screens are the images in this folder: the site's own code, with real doctrines and
made-up Ready marks. "Forward base" stands in for the deployment's name.

The list gets a tab for each place we fly from, and loses its search box and red outline. It replaces the list in
[doctrines](../doctrines/README.md). The page for one doctrine stays as it is there.

![The deployment's tab and the home staging's tab on desktop](tabs.webp)

![The same two tabs on a phone](phones.webp)

![The list today, on desktop and on a phone](today.webp)

## Why it changed

The list was designed for nine doctrines, four of them deployed. The outline held one full row of four. With thirteen doctrines and
five deployed, the fifth sat alone in a second row, in a box that was mostly empty, above smaller cards on other columns.

## What changed while designing it

| First boards | Approved | Why |
| --- | --- | --- |
| The outline replaced by a line above the deployed doctrines | A tab for each place | Asked for before the first boards were shared |
| Search on the first line | No search | A tab holds up to nine cards, so pilots look instead of typing |
| A third tab, "Elsewhere", for doctrines with no location | Two tabs. Those doctrines are in the home staging's tab | The tabs are our staging and our deployment, nothing else |

## The rules

- One tab for each active deployment, then the home staging. The page opens on the first, so on the deployment while there is one.
- A tab is the place's short name ("Amamake"). A viewer who may not know where the deployment is sees "Deployed".
- A doctrine flown from both places is in both tabs, so the number on its card goes.
- A doctrine with no location, or only other ones, is in the home staging's tab.
- With no deployment there is one place, so there are no tabs, only the cards.
- The address keeps the open tab, so a link opens the same one.
- Order inside a tab, type icons, pictures and Ready or Not ready stay as they are today.

## Structure

| Part | Desktop | Phone |
| --- | --- | --- |
| Cards | Three in a row, 377 by 252 (3:2), 10 apart | Two in a row, 174 by 131 (4:3), 10 apart. The last of an odd number takes the full width, 358 by 179 |
| Name | `--step-2` | `--step-0` |
| Type icon | `--space-xl` | `--space-l` |
| Tabs to cards | 24 | 24 |

Sizes are in pixels: use the nearest token. All cards are one size. The cover picture behind the title stays. Nothing moves.

## What it builds on, and what it lacks

- `PageLayout` takes `tabs`. `DoctrinesList` becomes one grid of `DoctrineTile`. `DoctrineSearch`, the tile's search code, the
  "no match" state and their strings go, with the search test in `testing/e2e/specs/doctrine_page.e2e.mjs`. Doctrines also leaves
  the pages in `search_and_filters.e2e.mjs`.
- `/partials/doctrines_component` reloads the list after an error, so it has to know which tab is open.
- **Places:** `doctrine_places` in `backend/fittings/helpers/doctrine_places.py` lists each doctrine under one place only, and
  `doctrine_places` in `doctrine_board.ts` drops a second one. Both have to allow two. Its "elsewhere" doctrines join home.
- **The row at the foot of a doctrine's page** (`DoctrineSwitcher`) reads the same places. It wasn't drawn: keep each doctrine in it
  once, and its "Elsewhere" group goes too.
- The picture is `doctrine_cover` (#4274).
