# Search and filters: one standard for every list

Status: built on every list ([#4196](https://github.com/minmatarfleet/minmatar.org/issues/4196)); "Left as they are" names
the exceptions. The screens are
the images in this folder: the site's own code with saved production data. Supply Chain's ISK figures are test numbers,
and the signed-in pilot is made up.

It was approved in the first round. The ask was that Universe's search and Rigs menu didn't line up, and how to make
every search and filter row the same.

## What was wrong

Measured on the live site at 1440px:

| Part | Today |
| --- | --- |
| Search box | 40, 46 or 66px high, 144 to 976px wide, on the left or the right, with or without its icon |
| Menus beside it | 43 or 46px high, some with no visible border |
| Universe on a phone | A 62px search, a menu at another height, and filters on two more lines |
| Open Rigs menu | Wider than its own box, and past the edge of the page |

## The rules

- One line above the list. The order is search, the one set of filters, menus at the right end, then sort.
- A second set of filters is always a menu, never a second row.
- A menu's button looks like a filter. It fills gold and shows how many are picked. Search and sort have a neutral outline.
- An open menu leaves out options that match nothing, applies as you tick, and has Clear only when something is picked.
  Nothing outside it repeats what is picked.
- The numbers on the filters follow what is picked in the menus.
- Options drop the word their group already says: "Subcapitals" under Production.
- Filters that don't fit on the line become a menu.
- On a phone the line is search plus one button. One filter is its own button ("Frigate 18"). More than one is "Filters",
  which opens the drawer in `docs/design/phone-filters/README.md`.
- Views, such as Basic and Advanced, are not filters. They keep their underline and their own line.

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Every part of the line | 44 high, 8 apart | the same |
| Line to the tabs above, and to the list below | 24, 24 | 20, 16 |
| Search | A quarter of the column (275 of 1152), icon 20, text 15, X once typed | The rest of the line, text 16 |
| Filter and menu button | 13px uppercase, 14 at the sides, gold outline at 45%, filled gold when picked | the same |
| Behind every part | Page color at 72%, so it reads over a cover | the same |
| Open menu | 8 under its button, right edges level, solid `#161616`, 36px rows, 16px boxes, counts on the right, two columns when long | The drawer: 44px rows, 20px boxes |

## What it builds on

- `Input`, `FilterChip`, `ChipGroup`, `Dropdown`, `Select` and `DialogButton` draw these rows today, each at its own size.
- `Dropdown`'s panel is at most 24rem wide, and Universe's menu asks for 40rem.
- Table headings have z-index 10000 (`--sticky-z-index`). An open menu has to sit above them, or its first rows are hidden.
- Picked filters fill gold since #4164.

## How it is built

- `FilterLine` draws the whole line from `FilterSet`s (`src/types/layout_components.ts`): what each question is called, its
  choices, and the Alpine property of the page that holds the pick. The page still does its own filtering.
- Its parts are `SearchField`, `FilterMenu` (a `Dropdown` `filter`), `FilterOptions` and `FilterDrawer`. Styles are in
  `styles/components/_filter-line.scss`, on every page, because htmx drops a partial's own `<style>`.
- `FilterLine` measures whether the chips fit and swaps them for a menu when they don't; there is no width to set.
- `counts` names an Alpine object of live numbers. A choice with 0 is left out of the menus; the chips stay, with their 0.
- Universe filters in the browser, over cards that are all on the page, and keeps `?view=` and `?rigs=` in the address.
- When the table's headings sort, `sort_in="drawer"` leaves sorting out of the desktop line.
- A doctrine is one pick from a long list, so on a phone it stays a native menu (`drawer_select`).

- The `end` slot takes what isn't a filter: a switch or a button. On a phone it goes under the line.
- A list that the server filters gives each set a `change`: Alpine that asks for the list again. The chips and ticks belong
  to no form, so the pick is sent once, from the page's own state. The admin lists do this through `ViewChips`.

## Lists that weren't drawn

- Corporation members: the views are the filters, Timezone and Status are menus, and a column's heading turns its order.
- Loyalty Points: the price settings stay in the "Filters" drawer with the filters, because both decide which offers show.
- Doctrines, Tribes, Freight history and Posts have only the search.
- Blueprints keeps a Search button: a search asks every pilot's blueprints, so it doesn't run while typing.

## Left as they are

- Moon tracking: a form of settings that a button runs, not a filter over a list.
- Recruits: its menu picks which corporation's recruits to load.
- Searches that add something or are the page itself: a ship to order, the build planner, the Learning Center.
- The battles of a campaign: a box of filters beside the list.
- A row of filters with no search, sort or menu: it is one `ChipGroup`.
