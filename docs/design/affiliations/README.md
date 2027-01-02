# Affiliations: what changed, and how it is built up

Status: approved design ([#3875](https://github.com/minmatarfleet/minmatar.org/issues/3875)), built. Agreements have three kinds: non-aggression pact, non-interference and other. [Agreements](../agreements/README.md) redraws them (#4253, built: they now hold what each side promised). The screens are the images in this folder. Sizes are measured on the boards,
in pixels: use the nearest token, not the number. The second round is built too: see "Second round" below, which wins over
the rest where the two differ.

Every group, emblem, system, pilot, agreement, staging, ship cache and note on these images is invented, and so is every number. The
page itself shows each group's own logo and its pilots' portraits.

`/intel/affiliations/` becomes one page for each group we deal with: where we stand, what we agreed, who to talk to, where they
live, what they own, and what we have written down. Today it is a queue of guesses about who flies for whom.

## Second round: the list, adding a group, and Recon

Approved a week after the page went live ([#4191](https://github.com/minmatarfleet/minmatar.org/issues/4191)). Screens: `list.webp`, `add.webp`, `recon.webp`, and `small.webp` for phones.
`enemy.webp`, `adding.webp`, `agreements.webp` and `phones.webp` are from the first round.

| Part | Live | Approved | Why |
| --- | --- | --- | --- |
| Group card | Logo beside the name, in a 110px text column | An equal tile: 112px logo, the name under it | Names broke into up to four lines, and cards had different heights |
| Row | Four cards, the first six of a section, then Show all | Five tiles, everything up to 20 in a section | Six in a row of four left a hole |
| "Staging not known" | Under every enemy | Off the list. The group's page shows the gap instead | It said the same on every card and nobody could act on it there |
| A new group | Find it with the search, open it, press Set standing | Add group beside the title: find it, pick the standing, and its page opens | Nothing on the list said that a group could be added |
| Empty stagings and ship caches | Hidden | For people who can add them, on enemies, neutral groups and groups with no standing: a dim picture card that opens the form | The gap is the request |
| Recon | Reads only | Adds structures, stagings, ship caches and notes, and answers recommendations | They are the ones who see it |

**The tile.** Name in Norwester 20px, centred, lines balanced, facts 14px. The logo's own colors sit behind it, blurred, at 30%. Under the
pointer they get a little brighter and the logo grows 6%. Nothing moves with reduced motion. The page's background stays as it is. Letters
set apart by a group ("H A L L O W") stay on one line.

**The sections.** Friends, Frenemies, Developing, Enemies, Neutral, then No standing yet: groups that have something saved and no standing.

**Phone.** Rows with a 52px logo, the name in Norwester and an arrow. Add group and Add are in the bottom bar. Dialogs come up from the bottom.

**What Recon can do.**

| | Recon |
| --- | --- |
| Structures, stagings, ship caches, notes | Adds them; changes and removes their own |
| Recommendations | Confirm and Not theirs, and Undo on their own answer |
| Standings, new groups, agreements, contacts, Edit group | Not offered, and refused by the server |
| Sees | What is for everyone and for Fleet Commanders. Never what is for Diplomats, and no hint that it exists |

The audience "Fleet Commanders" is then named "Fleet Commanders and Recon", because Recon reads everything saved for it, notes from before
included. Recon is the `intel.scouts` tribe group. Who edits is decided in `backend/intel/standings/access.py`, where one `can_edit` covered
everything before; `adds`, `saves_for` and `can_change` now say what Recon may do.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Standings | Allies, Enemies, Neutral | Friends, Frenemies, Developing, Enemies, Neutral | Most relations are in between |
| What the kills tell us | A tab called Likely | Recommendations | The word people use for it |
| Agreements | With one group, no shooting or not | Several groups in one, blue for one fight, structures off limits while ships stay fair game | Dealings with another group come in more kinds than yes or no |
| Not blue in EVE | A warning when an agreement and our contacts disagree | The other way too: still blue after a fight has ended | A standing set by hand is easy to forget |
| Contacts | Name, role, who talks to them | Their Discord name too, when we have it | Discord is where people talk |
| Staging | One | As many as they have, each with what it is for | Groups keep capitals and small fleets apart |

## Structure

**The list.** Friends, Frenemies, Developing, Enemies, Neutral, in that order. One line under each name says what matters: the
agreements, what is being talked about, or where they stage. The search finds any group in EVE, saved or not.

**A group.** Logo, name, standing, one Add button, then the tabs. Edit group is a quiet link at the bottom.

| Tab | What it holds |
| --- | --- |
| Overview | Friends and frenemies: agreements, who to talk to, stagings. Enemies: stagings, ship caches, the three surest recommendations. Then who they fly with and where they fight |
| Structures | Every structure we know, with its state and when it was last seen |
| Notes | Each with its writer and who can see it |
| Recommendations | What the evidence says they probably own. The row opens to the kills behind it. Confirm moves it to Structures, Not theirs hides it, and both can be undone |

**Add.** Six picture buttons: structure, staging, ship cache, agreement, contact, note. Each form ends with who can see it.

**Agreements.** Groups, kind, what we agreed, blue in EVE or not, until, agreed with, who can see it. Ended ones stay behind a link.

**Who sees what.** Everyone in the alliance, Fleet Commanders, or Diplomats, chosen on each thing. A pilot who can't see something gets
no hint that it exists, and the server leaves it out. A lock marks a section that isn't for everyone.

**Phone.**

| Desktop | Phone |
| --- | --- |
| Group cards in three columns | One row each, with the arrow on the right |
| Picture cards for stagings and ship caches | Rows with a 76 picture |
| Add in the header | At the end of the page, at full width |
| Structures as a table | Rows: the type, where, and the state when there is one |
| Recommendations with their buttons in the row | The buttons are inside the opened row |
| Dialogs | Long forms fill the screen, short ones come up from the bottom |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Page edge | The site's grid | 16 |
| Between sections | 32 | 24 |
| Between cards | 24 | 12 |
| Inside a card | 20 to 24 | none, rows have a line under them |
| Group logo in the header | 120 | 76 |
| Group logo in the list | 96 | 52 |

- Friend is `--alliance-blue` and enemy is red. Frenemy, developing and neutral are white: the word says it.
- Cards are a fill with no border. Actions in a row look like buttons.
- Add, or Set standing for a group with nothing saved, is the only red button on a group's page.

## What the site has to build on, and what it lacks

- **Groups and who flies with whom:** `IntelBloc`, `IntelAffiliation` and `backend/intel/affiliations/`
  ([docs/intel/affiliations.md](../../intel/affiliations.md)). They say who flies for whom. Nothing says where *we* stand with a group.
- **Standings to start from:** the parties of a campaign already have a side.
- **Structures:** the reported structures keep their owner as typed text, so one alliance can appear under two spellings.
- **Blue in EVE:** the alliance contacts scope is in `backend/eveonline/scopes.py` (Executor). Fleet Commanders can already set
  temporary standings on their own contacts.
- **Missing:** agreements, contacts, notes, stagings, ship caches, recommendations, and a Diplomats role.
