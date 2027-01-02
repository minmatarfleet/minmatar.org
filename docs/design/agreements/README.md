# Agreements with other groups: terms for each side, and who sees them

Status: built ([#4253](https://github.com/minmatarfleet/minmatar.org/issues/4253)). How it works now: [Affiliations](../../intel/affiliations.md). The screens are the images in this folder: the site's own code with
invented groups, regions, systems, pilots and terms. Real agreements never go on GitHub. It builds on
[Affiliations](../affiliations/README.md), which moved to Universe in [retiring the Intel page](../retire-intel/README.md).

The next round is approved and not built yet: [one list of every agreement, a simpler tab, and coalitions](../coalitions/README.md).

Before, an agreement was a kind (non-aggression pact, non-interference, other) and a box of text, shown in the group's Overview. It couldn't say that one side
promised more than the other, and its audiences were everyone in the alliance, Fleet Commanders and Recon, or Diplomats.

## What changes

| Part | Before | Approved |
| --- | --- | --- |
| Where it is | A section of Overview | An Agreements tab, second after Overview |
| Kind | One choice | Follows from what is ticked. One agreement can hold all three |
| Terms | Required text | Ticks, one column for each side |
| Text | "What we agreed", required | "Anything else", optional |
| Who can see it | Three audiences, one picked in advance | Four audiences, none picked in advance, and a choice is required |
| The list | Kind and end date | What **we** have to keep to, and only that |

"Other groups in it", "Blue in EVE", "Until", "Agreed with", ending an agreement and the blue warnings stay as they are.

## Terms

One table: a row for each term, a column for We and one for They. Pressing a term's name ticks both sides.

- **Non-aggression pact** ("Don't shoot"): everything, XL structures, L structures, M structures, drills, POCOs, miners, capitals. Everything covers the rest.
- **Non-interference pact** ("Stay out of fights in"): regions, added by name. Each becomes a row with its own ticks.
- **No warmongering**.

On the page, each kind is a row and the two sides stand next to each other. A side that promised nothing for a kind reads "No promise". Several
agreements with the same groups share one We and They heading.

## Who sees an agreement

Each audience includes the ones above it.

| Saved for | Who that is | How the site knows |
| --- | --- | --- |
| Strat FCs, executors and Diplomats | Strategic FCs, the alliance executor, and Diplomats | `fleets.manage_any`, `ALLIANCE_EXECUTOR_CHARACTER_ID`, and `intel.standings.diplomats` (the Diplomacy group in the Support tribe, which exists) |
| CEOs and directors | The CEO and directors of each corporation in the alliance | `EveCorporation.ceo` and `.directors` |
| Alliance, no trials | Full members | `UserCommunityStatus` is active |
| Everyone | The whole alliance, trials included | Who can open Affiliations today. Not associates, militia or the public |

- Fleet Commanders and Diplomats record agreements, as today. A writer always sees their own.
- A Fleet Commander who isn't a Strategic FC doesn't see the ones in the first row, unless they wrote them.
- Structures, stagings, ship caches, contacts and notes keep the audiences they have.
- **The tab shows only when there is an agreement this pilot may see.** Never "No agreements" to someone who can't see one: it would be wrong,
  and they might shoot. When Overview has nothing else to show, the tab takes its place.

**Still open:** whether a pilot who can't see an agreement is told that there is one ("We have an agreement with them. Ask a Strat FC before you shoot.").
It was built as the approved screens show it, with no sign of it. The line is drawn on the canvas, if that changes.

## What the build settled

- No agreement was saved in production, so nothing was converted. The `agreement` column is dropped in the release after this one.
- A region added from the search starts ticked for both sides. One without a tick isn't saved.
- "Everything" covers the other terms of its side, which fade while it is ticked.
- There is no new permission: Strategic FCs, the executor, and CEOs and directors are read from the roles in the table above.
- Pilots on leave can't open Affiliations at all, so the question whether they read as full members doesn't come up.
- With only ended agreements left, the tab lists them instead of a link to them.
