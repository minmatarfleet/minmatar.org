# Deployment Update card

Status: approved and built (#4168). It replaced the tab on the bottom bar. Fleets and pilots on the screens are made up.

A card slides in with the campaign's art, its name and one button. The pilot opens it, closes it, or lets it leave.

![The card on desktop and on a phone](card.webp)

**Fleets, 1440 wide**

![The card in the bottom right corner of Fleets](desktop.webp)

**Guides, 1680 wide**

![The card over the empty margin beside Guides](wide.webp)

**Phone, 390 wide**

<img src="phone.webp" width="390" alt="The card above the bottom bar on a phone">

**What it replaces**

![The Deployment Update tab, on desktop and on a phone](today.webp)

## How it behaves

| When | What happens |
| --- | --- |
| The page has loaded | It arrives after about a second: from the right on desktop, from below on a phone |
| Nobody touches it | It leaves after 10 seconds and comes back the next day, three times at most |
| It is pointed at | It stays, and leaves 3 seconds after the pointer does |
| It is closed or opened | It stays away until the deployment changes |
| The pilot is on the deployment's own page | It isn't shown |
| It has the keyboard focus | It stays, as when it is pointed at. It never takes the focus itself |
| The analytics question is open | It waits for the answer |
| The page pins a strip of its own to the foot of the screen | It stands above the strip |
| There are several deployments | One card a day, the one shown least first |
| The pilot asks for less motion | It appears without sliding |

## What changed while designing it

1. **Five fixed places** (a bigger tab, a stamp in the margin, a sidebar button, the top and the end of the page). All were turned down
   for something that pops in and can be put away.
2. **Four pop-ins** (picture, stamp, poster, one line). The picture was liked, but the campaign's art was used as it was: mostly fire
   texture, and hard to read at 340 pixels wide.
3. **Three pictures** (one ship, the campaign's stamp, the campaign's art calmed down), each with a button and the ISK destroyed. The
   calmed art was chosen. The number went, and the button took the full width.

## Sizes and style

| Element | Desktop | Phone |
| --- | --- | --- |
| Card | 360 by 240, 24 from the right edge and above the bar | 16 from each edge, 208 high, 16 above the bar |
| Inside | 20 padding, 16 between name and button | 16 padding, 12 between name and button |
| "Deployment Update" | Norwester 16, fleet yellow | The same |
| Campaign name | Norwester 26, white, one line | Norwester 24 |
| Button | 44 high, full width, the site's `secondary` (drawn light with dark text) | The same |
| Close | 44 by 44, top right, on a soft dark spot | The same |

Sizes are in pixels: use the nearest token.

**The picture** (`art.webp`, 720 by 480) comes from `providence-campaign.webp`: the ships are cut out by their darkness, the fire behind
them is blurred and dimmed to about 80%, and the ships go back on top, sharp. It is cropped so that two or three ships sit above the
name, and it fades to near black behind the words. It lives in `frontend/app/public/images/deployments/`, and
`src/data/campaigns/deployment_art.ts` says which campaign uses it. A new campaign's art needs the same treatment.

## What it builds on

- `DeploymentUpdate.astro` finds the deployment and keeps what was opened, and what was shown when, in the browser. It loads into
  the slot of `PageBar` and takes no room there.
- `AnalyticsConsentBar` uses the same corner, so the card waits until that question is answered.
- `Button` has no light variant, so the card uses `secondary`, which reads well on the dark foot of the picture. A light one would
  need a person's justification.

A deployment with no campaign was never drawn. It is the same card on a plain rust sky, with the station's name and "See the station".
