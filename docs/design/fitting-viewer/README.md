# Fitting viewer: what changes, and what it builds on

Status: built ([#4287](https://github.com/minmatarfleet/minmatar.org/issues/4287), rules in [fittings.md](../../fittings.md), "What an
opened fit answers"). The screens are the images in this folder:
the site's own pages with a prototype on top. The pilots, skills, stock, prices and changes are made up, and "Forward base" stands in
for the deployment's name.

A doctrine's ship loses its Copy button, so a click always opens the viewer. The viewer has four tabs beside the ring: Overview, Skill
plan, Purchase and History. It changes the viewer from [fitting-detail-view](../fitting-detail-view/README.md) and the tab from
[fitting-history](../fitting-history/README.md). Where they differ, this page wins.

![A doctrine's ship without Copy, and the viewer's tabs](tabs.webp)

![Over on CPU, refits open, little for sale, no changes yet, the fit's own page and a small laptop](states.webp)

![The viewer and its tabs on a phone](phones.webp)

![Copy over a doctrine's ship, and the viewer today](today.webp)

## What changed while designing it

| Earlier boards | Approved | Why |
| --- | --- | --- |
| A tab with every part, its price and its stock | A count for each place, on contract and on market | The question is "can I buy it where we live, and how many are there?" |
| Two stacked lists of labels and numbers | One grid with large counts | Four answers are read at a glance |
| "Market availability" | "Purchase" | It says what the pilot does there |
| Power grid and CPU bars under the ring | Only the red line when a fit is over | A fit that fits needs no numbers |
| Cargo as a closed row | Not shown | Copy fit brings it along |
| History as a closed row | A tab, always there | People need to see it |
| Links to more fits with the same tags | Gone | They led away from the fit |

## Where everything went

| Today | Now |
| --- | --- |
| Copy on a doctrine's ship | Copy fit in the viewer |
| Black bar behind the title | Gone: the title sits on the nebula |
| Used for | Gone. The tags still filter the fittings list |
| Who flies it, with kills and losses | Five faces with names |
| Power grid and CPU bars | Gone. Over: the red line with See swaps |
| Cargo, fit text | Gone. Both are in Copy fit |
| Pods, refits | Closed rows in Overview, only when the fit has them. Each keeps its own Copy |

## Purchase

- A row for the home staging, then the deployment. Columns: On contract, On market.
- "On market" is the number of complete ships the sell orders there could build: for the hull and each module and drone, the units for sale divided by
  how many the fit needs, and the lowest of those. Cargo isn't counted.
- "From" is the lowest contract price, or the cost of all those parts at their lowest price. Nothing there: a grey 0 and no price.
- Contracts are for pilots with `market.contracts.view`, and the deployment's row for viewers who may know where it is. The server leaves both out.
- An earlier line with price, stock and SRP was taken off the fit at request. This is a tab of its own, and has no SRP.

## Structure and style

| Part | Desktop | Phone |
| --- | --- | --- |
| Viewer | 44rem high on every tab, less on a short window. Only the tab scrolls | The drawer, with the ring above the tabs |
| Title | 40, on the nebula | As today |
| Ring | 29rem column | Full width |
| Faces | 64, five in a row | 56, five in a row |
| Purchase counts | `--heading-font` 2.5rem, `--highlight` gold, grey for 0 | The same |
| History row | Arrow, date 7rem, 36 picture, what, who 8.75rem | Picture, then date and who, with "what" under them |
| Doctrine ship | The picture grows a little on hover, its border stays | No hover |

The nebula behind the viewer and the fit's page stays as it is. Apart from the hover, nothing moves, and with reduced motion that doesn't either.

## What it builds on, and what it lacks

- `DoctrineShipCard`, `FittingView` and `FittingDetails` (the tabs, for the viewer and the fit's page), `FittingOverview`, `FittingPilots`, `FittingExtras`, `FittingRing`,
  `FittingOver` and `FittingHistory`. Purchase is a new block.
- The row's picture is the first module or cargo item that changed, and the ship for a new name, text or refit.
- `FittingView` is in `frontend/app/rust/library.ts`, so the pull request needs a person's justification.
- Purchase needs an endpoint for one fit. `EveMarketItemOrder` holds the sell orders and the contracts are stored too, for both places.
- Measure the tabs in the viewer, which is narrower than the page: a long fourth label puts tabs under More beside the ring.
