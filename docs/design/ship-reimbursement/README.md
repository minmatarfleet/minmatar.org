# Ship Reimbursement: what changed, and how it is built up

Status: approved design, not built yet ([#3862](https://github.com/minmatarfleet/minmatar.org/issues/3862)). The screens are
the images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number. Every ISK
amount, percentage, pilot and claim is made up.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Role cards | Small tiles in a new style | The old page's cards: a ship picture, the ISK approved and rejected, then the ships | The old cards were what people had liked |
| Text on a card | Why the role is covered | "Covers about X% of a fitted ship" | The number says it |
| Period | 90 days | A 90 days / All time switch | Some roles have few claims in 90 days |
| All ships | A second view beside the cards | "Show all 8 ships" on a card with more than four | The cards were enough |
| Three rule boxes | Above the cards | Gone. Two sentences on what SRP is, with Learn more | Pilots need to know what the program is and what pays for it |
| First tab | Your losses | Overview | It explains the rest |
| Killmails tab | "Killmails" | "Queue" | It is a list of claims waiting for an answer |
| Your losses | Only the list | What the pilot has been paid, beside the average pilot | The page never said |
| Markee Dragon | A box at the end of the page | One bar at the bottom of the screen: logo, code, one button | It should always be in view, and stay quiet |

## Structure

**Overview, desktop.** Two sentences and Learn more on the left, the period switch on the right, on one line. Then three columns of
cards with 12 between them. In each card: the picture, the role's name, the share covered, the ISK approved and rejected, and up to
four ships.

**Your losses, desktop.** One strip: ISK paid, claims, the comparison with two bars, the period switch. The live list of losses is
under it, unchanged.

**Queue and SRP amounts.** The live pages under the shared header. SRP amounts is the gear, has Add hull beside it, and gets a
Fleet role column that also feeds its filters.

**Phone.** The same parts in a different structure:

| Desktop | Phone |
| --- | --- |
| Three columns of open cards | One column. The first card is open, the others open on tap |
| Period switch beside the text | Full width under the text, and at the foot of the strip on Your losses |
| Bar: logo, code, "Buy PLEX or game time to support SRP" | The mark without its name, code, "Buy PLEX or game time" |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Page edge | Unchanged | 16 |
| Tabs to content | 32 | 24 |
| Inside a card | 20 | 16 |
| Height of the bar | 64 | 68 |
| Switches and rows that can be tapped | 44 high | 44 high |

- Approved is a green triangle and rejected a red one, with the ISK in white. No badges.
- The pilot's bar is `--fleet-yellow` and the average is a dull grey-brown.
- Amounts keep their decimals (2.75B). The live page rounds them to one.
- "Buy PLEX" is the dark button. Submit killmail stays the only action on a loss.

## Card pictures

Six are new, cut from the game's ship renders to match the three the site already had. They are in `covers/`, named by ship type id.

| Role | Picture |
| --- | --- |
| Damage | `covers/17726.webp` |
| Remote Repair | `covers/11987.webp` |
| Fleet Support | `sbcapital-srp-cover.webp`, already in `public/images/` |
| Dreadnoughts | `dreads-srp-cover.webp`, already in `public/images/` |
| Carriers | `carriers-srp-cover.webp`, already in `public/images/` |
| Force Auxiliaries | `covers/37604.webp` |
| Fleet Disruption | `covers/22452.webp` |
| Cynos | `covers/11965.webp` |
| Capacitor Warfare | `covers/17920.webp` |

## What the site has to build on, and what it lacks

- **Tabs and gaps:** `helpers/page_tabs.ts`, `SectionTabs`, and `data-spacing="compact"` on `PageWide`, as on the buyback pages.
- **Cards:** `Tile` and `ItemBadge`. The old page's `SRPTile` is in git, removed in #3811.
- **Learn more:** `ButtonSRPLearnMore` opens the existing window.
- **Fleet role:** `ShipReimbursementProgram` has none. The names come from `backend/fittings/fleet_role.py`, plus Dreadnoughts,
  Carriers, Force Auxiliaries and Cynos.
- **The share covered:** nothing works it out today. On the boards it was what SRP pays divided by the average zKillboard
  value of our losses of that ship in 180 days, or the price of our fit when there were none. It leaves out insurance.
- **Approved and rejected ISK:** `GET /srp/stats/history` has the totals by period, but only counts for each ship.
- **The pilot's own totals and the average:** no endpoint gives them.
