# Doctrines: what changed, and what it builds on

Status: built ([#3806](https://github.com/minmatarfleet/minmatar.org/issues/3806)), except the viewer's own redesign (#3802). The screens are
the images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number.

The **list** below is replaced by tabs without a search box: see [doctrine-tabs](../doctrine-tabs/README.md). The doctrine page still holds.

"Forward base" stands in for the deployment's name. The pilot, their ships and the pilots in the viewer are made up.

## The small changes, and why

**The list**

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Finding a doctrine | Text rows, small pictures, or a list with a preview | Small pictures with the name on them | Pilots know a doctrine by its ship |
| Deployed doctrines | Behind a second location, as today | On the same page, first and larger, in one red outline labelled "Deployed to" the place | The most opened doctrine was behind the greyed-out location |
| Doctrine type | A word on each card | The live card's corner icon | Pilots already read the icons |
| What the pilot is missing | A label for each reason | "Ready" or "Not ready" | The reason belongs on the doctrine's page |
| A search result | The doctrine's own picture | The ship that matched | It shows why the doctrine is there |

**The doctrine page**

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Why you aren't ready | "Not ready", then every reason | One sentence and one button | The sentence already says it |
| No ship | Hull, price and place | "You have no ship for this doctrine. It's available on contracts." | The contracts page has the rest |
| Ship cards | Different sizes, with labels and lines of text under some | One size, a clean picture, the name on one line under it | Uneven cards were hard to scan |
| Ship pictures | A strip that cut the hull, with the name on top | The whole hull with nothing over it | At this size the name hid the ship |
| Ships you aren't ready for | "Not ready", then warning icons for hangar and skills | Nothing. Only "Ready" is marked | Most ships had a mark, so it said nothing |
| Academy ships | Outline, name and "For Academy pilots" | The Academy logo at the top left, grey for pilots outside it, with "Academy pilots" on hover | The logo is enough |
| Opening an Academy ship | The fit, with a note on it | A question first, for pilots outside the Academy | A phone has no hover |
| SRP | A boxed tag, then plain text | Cut for now | It didn't help choose a ship |
| Role names | Centred beside their ships | At the top of their row | Centred looked wrong once a role had two lines of ships |
| Roles | Small ones shared a line | One role per line | The same place to look in every doctrine |
| Search | On this page too | Only on the list | The page is short enough to look at |
| A ship's fit | A window drawn for this page | The fitting viewer from [#3802](https://github.com/minmatarfleet/minmatar.org/issues/3802), with one extra panel | One component, two pages |

**The doctrine switcher, at the bottom of the page**

1. Tiles with colours, type icons and the deployed outline. Too much for moving between pages.
2. The corporation page's logo row, in grey, with only the open doctrine in colour. Right idea, no order to it.
3. Grouped by location, with the place beside its doctrines. The place belonged above them, as the Rat Chronicle does with eras.
4. The place above, on its own line. Too tall.
5. The place set into the line above its doctrines, with a tick at the end. Right, but the line didn't meet anything.
6. Approved: a bracket for each place. It starts at the first picture's left edge, ends at the last name's right edge, and turns
   down 6 at both ends.

## Structure

**List, desktop.** One 1152 column. The search box sits on the title's right. Deployed doctrines are four across and larger, the
rest five across, 8 apart. The outline sits outside the column, so the pictures in both groups line up.

**Doctrine, desktop.** Title, description, the one-sentence bar, then the roles.

- Each role is a 128 column for its name and a row of cards: six across, 162 wide, 88 high pictures, 8 apart. A thin line
  separates roles.
- The switcher is 50 high and stays at the bottom of the window. Pictures are 24, names 14, place names 11. The open doctrine
  has a 2px `--fleet-red` line exactly as wide as its picture and name.
- The open doctrine's place and bracket are `--fleet-yellow`. The other is grey.

**Phone.** A shorter page, not the desktop one stacked. Napocs went from 2,300 to about 1,000 high.

| Desktop | Phone |
| --- | --- |
| Every role open | One open at a time. The first starts open |
| Dreads, carriers and FAX on their own lines | One "Capitals" row |
| Description under the title | "About Napocs", closed, at the end |
| The whole switcher | Slides sideways, and a doctrine is always cut off at the edge so it's clear there are more |
| The viewer over the page | Full screen, with the doctrine's name at the top left to go back |

## What the site has to build on, and what it lacks

- **Viewer:** `FittingView`, as redesigned in #3802. The doctrine only adds the "Not in" panel above "It fits". Build it once.
- **Switcher:** `CorporationLogoRow` has the grey logos, the links and the centring. It has no groups or names, and
  `XFadeScroll` fades its edges, where the design cuts them off.
- **Outline:** `ShipOutlineLabel` has the look, but goes around one ship and only knows doctrine labels.
- **Skills:** `get_my_doctrine_skill_plans` says which characters can fly each fit, and whether the pilot is in the Academy.
- **Where ships are:** `_parked_hulls` in `backend/fleets/helpers/ship_targets.py` works it out for a fleet's form-up. The
  doctrine needs the same for its own locations.
- **Places:** `/locations/stagings` gives the home staging and the deployments the viewer may see.
- **Send by freight:** `/market/freight/calculator/` takes `?to=`.
- **Role groups and order:** `doctrine_groups.ts`, unchanged.
