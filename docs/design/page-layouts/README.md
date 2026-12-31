# Page layouts: what changed, and how they are built up

Status: approved design. Built: every page is on the shared layouts. It was built in two parts: the shared layouts ([#4006](https://github.com/minmatarfleet/minmatar.org/issues/4006)) and then every page moved onto
them ([#4007](https://github.com/minmatarfleet/minmatar.org/issues/4007)). The screens are the images in this folder. Pilots, groups in the timers, the station and every figure are made
up. Sizes are measured on the boards at 1440x900 and 390x844, in pixels: use the nearest token, not the number.

It builds on `docs/design/share-and-headers/` (#3979) and changes its title size, tab size and spacing. The rules there about
share, and about only tabs under a title, stay.

## What production has today

Measured on 27 pages at 1440: titles at three heights and in two sizes, header buttons at five heights and three right edges, and
0 to 70px from the tabs to the content. Five different strips appear along the bottom of the screen.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Settings | Where each page had it | The gear at the right end of the tabs, on every page (your account keeps the word Settings) | It has to be in one place |
| Info | A large `?` in a circle | A small `?` after share, the same size | Both are attached to the title |
| Main button wording | As on each page | Four verbs, and the page's button says the same as its form's | The same job had two names |
| Bottom bar | Phones only | Phones always, desktop once the title's button has scrolled away | The action stays easy to find on a long page |
| Deployment | A red banner with a Hide button | A small tab on the bar, with campaign art and a red dot | The banner covered the page on every visit |
| Leaderboards | In the strip under the title and in the bar | Gone from the bars | They have moved to the tribe pages |
| Deployment tab | A plain box | Angled edge, Norwester, art behind it | A plain box looked clunky |
| Header and tabs | Large title, tabs in gold with padding around each | Smaller title, quiet grey tabs that start on the title's left edge | The two competed, and nothing lined up |
| Battle reports' title | Its own name | "Fleets", with Battle reports as the open tab | The title jumped when the tab changed |

## The five layouts

| Layout | For | Pages |
| --- | --- | --- |
| List | Pick from many | Fleets, orders, timers, battle reports, members, fittings |
| One thing | Everything about one item | A fleet, order, fit, D-scan, battle report, campaign |
| Form | Fill in, with the result beside it | Schedule fleet, create order, create report |
| Guide | Read, with the contents beside it | Guides, posts |
| Menu page | Pick where to go | Market, Tools, Industry, Alliance |

Settings pages already share a layout (`SettingsLayout`). Home, the corporation slideshow, the quiz and the monthly reports keep
their own.

## Where everything goes

1. **Share, then info,** on the end of the title.
2. **The main action,** red, level with the title. At most one grey button beside it. No icons in either.
3. **Tabs,** under the title and starting on its left edge. Nothing between the two.
4. **Settings,** the gear at the right end of the tabs. On phones it stays outside More.
5. **Search and filters,** the first line of the list: search left, sorting right.
6. **A card's buttons,** at its foot.
7. **A form's button,** after the last question. Full width on phones.
8. **Everything else,** quiet links at the foot of the page.

**Wording:** Create makes something new. Add records something that is already in EVE. Submit means someone has to approve it.
Save changes something. `wording.webp` lists each button that changes.

## The bottom bar

- On desktop it appears once the button beside the title has scrolled away. On phones it is always there.
- It says where you are, then at most one live fact, then the buttons on the right with the red one last. Phones show the
  buttons only, with one line above them for a countdown, unsaved changes or picked items.
- Unsaved changes and picked items take the bar over until they are dealt with.
- It never repeats a button that is on the screen: on a form it goes away when the form's own button comes into view.
- A page with no action has no bar.
- Pages pilots browse one after another have their switcher in the bar, in place of the page's name: the corporations' logos,
  for a pilot who came through Our corporations. It stays at every width, and the buttons join it as usual.
- **Deployment Update** sits on the bar's top edge, or at the foot of the screen when there is no bar. It opens the campaign. The
  campaign's name shows on hover. Once opened it goes plain, and it lights up again when the deployment changes. It isn't shown
  on the campaign's own page.
  A card that pops in will replace it (#4168, [design](../deployment-update/README.md)).

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Column | 72rem (1152), was 70rem | Full width, 16 from the edge, was 9 |
| Two columns | 800 + 32 + 320 | One column |
| Title | 48, line 56, 90 from the top | 34, line 40, 75 from the top |
| Share and info | 20, 44 tap area | 16, 44 tap area |
| Header buttons | 48 high | 48 high, in the bar |
| Tabs | Norwester 18, 48 high, 166 from the top, 32 apart | Norwester 16, 133 from the top, 20 apart |
| Tab colours | Grey `#b3aa98`; open tab white with a 3px red line; one `#333` line under all of them | The same |
| Tabs to content | 24 | 24 |
| Title to content, no tabs | 33 | 33 |
| Bar | 72 high, on the content column | Buttons 48 high, one line above when needed |
| Deployment Update | 34 high, Norwester 16 | 34 high, 44 tap area |

## What the site has to build on, and what it lacks

- **Header:** `PageTitle`, `PageHeading`, `PageHeader`, `PageActions` and `SectionTabs`. Of 357 page files, 46 use `PageHeading` and
  167 fill the header slot themselves, which is where the differences come from.
- **Tabs that don't fit:** `helpers/section_tabs_overflow.ts` decides what goes into More from the tabs' widths alone. Once tabs are
  set apart with a gap, it has to count the gap too, or the last tab lies over More.
- **The bar:** `SaveBar`, `CampaignEnlistBar`, the picks bar on Market seeding, `RankingReel` and `DeploymentBanner` each draw
  their own strip. One bar replaces them. The deployment news needs to remember what a pilot has opened, as the banner's Hide does.
- **Leaderboards:** `RankingReel` is on the fleet list, Orders and its history, both freight pages and market health. The links beside it
  (Become a supplier, Become a trucker) move to the foot of those pages.
- **Shared parts:** all of this changes shared components and the width and spacing tokens, so a person has to write the
  justification.
- **Not drawn:** a deployment with no campaign (it should open the station), and very large monitors.
