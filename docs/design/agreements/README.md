# Agreements with other groups: terms for each side, and who sees them

Status: approved ([#ISSUE](https://github.com/minmatarfleet/minmatar.org/issues/ISSUE)), not built yet. The screens are the images in this folder: the site's own code with
invented groups, regions, systems, pilots and terms. Real agreements never go on GitHub. It builds on
[Affiliations](../affiliations/README.md), which moves to Universe in [retiring the Intel page](../retire-intel/README.md).

Today an agreement is a kind (non-aggression pact, non-interference, other) and a box of text, shown in the group's Overview. It can't say that one side
promised more than the other, and its audiences are everyone in the alliance, Fleet Commanders and Recon, or Diplomats.

## What changes

| Part | Today | Approved |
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

**Open:** whether a pilot who can't see an agreement is told that there is one ("We have an agreement with them. Ask a Strat FC before you shoot."). The
approved screens give no sign of it, as today. The line is drawn on the canvas.

## What the build needs

- Terms for each side on the record, in place of `agreement` and the required text, and the four audiences for agreements only. On January 1, 2027 no
  agreement was saved, so check again before building, but there should be nothing to convert.
- The new audiences in `backend/intel/standings/access.py`, where every answer is built from what the viewer can see: counts, the list's lines, search and
  the blue warnings included. Pilots on leave aren't trials: decide with the build that they read as full members.
- The same rules in the pilot MCP (`backend/agent_access/affiliation_tools.py`), which reads and saves agreements too, and its public `/mcp/` page.
- A permission that gives Strategic FCs, the executor, and CEOs and directors their audience. `backend/groups/features/registry.py` has one for
  Diplomats and Fleet Commanders only.
- On the page: `StandingGroup`, `StandingAgreements`, `StandingRecordForm` and `helpers/intel_standings.ts`.
- Ending one says "Neither side has to keep to it from now on." Today's line for a non-aggression pact, "We can shoot each other again", is wrong for one
  with other terms in it.
- Update `docs/intel/affiliations.md`.
