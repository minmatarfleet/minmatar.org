# Pilot achievements: what changed, and how it is built up

Status: built ([#3869](https://github.com/minmatarfleet/minmatar.org/issues/3869)); how it works is in
[docs/achievements.md](../../achievements.md). The screens are the images in this folder, and every stamp is in
`frontend/app/public/images/achievements/`. Sizes are measured on the boards, in pixels: use the nearest
token, not the number. Every pilot, count and rank is made up. The milestones are real.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Look of a badge | Flat circles like the house team emblems, then metal frames, then a bright scene per campaign | A postage stamp in the colours of our posters | The first three were disliked at sight: old, too grim, too colourful |
| Picture | A scene or a flat icon | One cut-out of real EVE art, on a plain ground | It has to be recognised at 76px, and flat icons looked worse beside engraved ones |
| Deployment | A ship | The place: a structure, a moon, an asteroid | A deployment is a region, and ships are for roles |
| Fleet roles | Logi FC, Links, Cyno, Scout | The six roles of the Fleet Roles guides, plus Fleet Command | They have to match what pilots are taught |
| Better editions | Gold only | Standard, bronze, silver, gold, platinum | There is something to earn between the first fleet and the hundredth |
| Milestones | The same four for every role | Set for each role | Some roles are flown ten times as often as others |
| Pile | The count on the stamp | The best paper on top, the lesser ones behind, the count in the caption | The paper already says how far a pilot has come |
| Positions held | Stamps, under "Leading" | Administration cards, like an ID badge | A position is given, not earned by flying |
| Weekly awards | Six names such as Iron Wall and Pathfinder | "Top solo pilot" and five more | The name says what was won |
| Campaign awards | Warlord, Closer | Top Scorer, Plexer | Nobody could tell what the old names were for |
| Achievements page | A plain grid, then one big stamp with the rest around it | A printed sheet for each kind | It reads as a collection, and the kinds stay apart |

## Structure

**Header.** Portrait and name; a pilot's page adds positions and corporation. The Characters tab first had positions, "Flying with
us since" and three stamps under the tabs; they were removed because the Achievements tab has the stamps. The background is the art of the campaign the pilot fought in most.

**Achievements, desktop.** Three rows with 28 between them: Deployments, Fleet roles, then three administration cards beside
Weekly tops. A pilot with only deployments and roles gets the two sheets side by side.

**A deployment, opened.** A window 860 wide over the page: the stamp and dates, three figures, the ten pilots with the most days,
one button to the campaign. The pilot's own row is highlighted.

**A new pilot.** The current campaign's stamp in grey, one sentence, one button.

**Phone.** The same order in one column.

| Desktop | Phone |
| --- | --- |
| Deployments: six across | Three across |
| Fleet roles: seven across | Four across |
| The rank under a deployment ("2nd of 200") | Left out: the stamp has it |
| The window in the middle | Full width under the top bar |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Sheet: paper edge | 16 | 12 |
| Teeth round a sheet | every 14, holes 4.4 in radius | the same |
| Stamp on a sheet | 140 wide, 124 for roles | 92 wide, 74 for roles |
| Administration card | 200 by 350, corners 14 | 114 by 196, corners 9 |
| Between sheets | 28 | 18 |

- **Colours:** rust red `#b53620`, cream `#f1d9a0` and near-black `#17100d`, as on the posters. Nothing else, apart from the metals.
- **The ground says the kind:** red for a deployment, black for a role, cream for a weekly top. The sheet behind has the same colour.
- **The height of a sheet is a multiple of 14,** or the teeth are cut off at the bottom edge.
- **Metals:** a gradient with one light band. The small second line is darker on bronze, where red can't be read. Platinum is a cool
  steel with a second thin line inside the edge, so it isn't taken for silver.
- **Lettering on a stamp** is Norwester, one or two short words. The second line says which one it was, or what it was for.

## The stamp files

448 by 504, see-through background. The paper itself is 385 wide and 6 from the top, so size and line up by the paper, not the picture.

| Files | What they are |
| --- | --- |
| `deployment-<name>`, `-gold` | Flew in it, and top ten |
| `award-<name>` | The three awards at the end of a campaign |
| `role-<name>-first` | One fleet: a single stamp |
| `role-<name>-standard` to `-platinum` | The pile at each milestone |
| `top-<name>`, `-pile` | A weekly top won once, and more than once |
| `card-<name>` | The picture for an administration card |

The rank on a gold deployment and the number of wins on a pile are left off, because the page draws them. A new campaign needs
a stamp of its own: one cut-out of a place, never a ship.

## What the site had to build on before this, and what it lacked

- **Awards:** `backend/campaigns/constants.py` has the names and `campaigns/services/awards.py` gives them out, for each campaign and
  only to pilots who enlisted. No page about a pilot shows them.
- **Fleets by role:** `EveFleetInstanceMember.ship_type_id` says what was flown. The ships for each role are only in the frontend
  (`src/data/fleet-roles/`), and Damage has no list.
- **Deployments:** two campaigns are in the database. The older ones are pages written by hand, without dates or areas as data.
- **A pilot's page:** none exists.
