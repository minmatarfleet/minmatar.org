# Intel affiliation database

Who really flies for whom. Some groups aren't in a big alliance on paper but are that alliance in practice: alt alliances, pets and pilots who always fly with them. The affiliation database learns these from kill history, the intel team confirms them, and every intel tool groups pilots by the result.

The example it was tuned on is Scary Wormhole People (alliance 99010022, run by the corp TDSIN). It had Snuffed Out on 20% of its sampled kills, in all 12 of its active months, while it was only 1.9% of Snuffed Out's kills.

## Words

- **Bloc**: a real-world group, named by us (`IntelBloc`). It is anchored on its main alliance, which belongs to it without an affiliation row.
- **Affiliation**: a subject (alliance, corporation or character) belonging to a bloc (`IntelAffiliation`). It has a relation, a status and its evidence.
  - Relations: `pet`, `alt` (alt alliance), `ally`, `associate` (a pilot outside the bloc who keeps flying with it), `member`.
  - Statuses: `suggested` (shown as "likely"), `confirmed`, `rejected`.
  - `ended` means an inferred row has had no evidence for six months (a former pet).

## How it fills up

All code is in `backend/intel/affiliations/`. Thresholds and their reasons are in `constants.py`.

1. **Sightings** (`sightings.py`, hourly). These count every group seen since the last pass, reading feed killmails by the `created_at` index and the victim from its stored columns:
   - attackers and victims on feed killmails;
   - alliances, and corporations outside an alliance, in shared Local reports. A Local report counts three sightings, so it queues the group at once.

   A group is queued after three sightings. It is queued again when it is still seen 30 days after its last investigation, and 6 hours after a failed one.
2. **Investigation** (`investigate.py`, every 10 minutes, three groups a run, highest priority first).
   - For each of the last 24 months, it reads one zKill page of the group's kills and one of its losses. zKill returns full killmails, 200 a page, so no ESI call is made per mail.
   - Each month becomes `IntelCoAttack` rows:
     - `shared`: the group's sampled kills the partner was also on;
     - `militia_shared`: the shared kills where both flew for the same militia;
     - `against`: the group's sampled losses the partner shot.
   - Mails with more than 60 attackers are skipped (blobs and structure bashes). NPC corporations are never groups.
   - A month that had ended when it was read is never read again, so a re-investigation costs about two months.
3. **Scoring** (`score.py`). It runs after each investigation and nightly for everything.
   - A **pet** has the partner on at least 20% of its kills, in at least 3 months, and leans on it at least twice as much as the reverse. If kills between the two exceed 20% of the shared ones, the link is ruled out. Below that, they lower the confidence.
   - Each group is judged over the whole 24 months and over the last 12, and the stronger lean wins.
   - Two groups that lean on each other about equally are **allies**; the smaller one joins the bigger one's bloc.
   - Shared kills mostly flown for the same militia are skipped: Local already shows militia by faction.
   - A partner is only judged once its own history is in, so scoring queues it first.
   - After a main's investigation, its ten most frequent partners are queued. Pets are a small share of a main's kills, so this is how they are found.
   - An **associate** is a character outside the bloc on at least 6 of its sampled kills, across at least 3 months. Our own characters are never suggested; they are listed in the members check instead.
4. **Review** (website, `intel.affiliations` feature). The intel team can:
   - confirm (optionally correcting the relation or the bloc) or reject a suggestion;
   - add affiliations by hand (always confirmed);
   - rename blocs, add notes, and merge one bloc into another.

   Scoring never changes a confirmed row's relation or status and never touches a rejected one.

## Standings and what we know

`/universe/affiliations/` is where the alliance keeps where it stands with other groups. Anyone in the alliance reads it. It was under `/intel/affiliations/` until January 2027; those links redirect. The design is in [docs/design/affiliations](../design/affiliations/README.md). Code: `backend/intel/standings/`, endpoints in `backend/intel/endpoints/standings/` (`/api/intel/standings`).

- **Standing** (`IntelStanding`): one per alliance or corporation: friend, frenemy, developing, enemy or neutral. A developing one can say what we're talking about (`talking_about`): one line under its name in the list, read by everyone in the alliance. It has no audience of its own, so anything secret goes in a note. Any other standing clears it.
- **Record** (`IntelRecord`): a structure, staging, ship cache, agreement, contact or note about a group. Every record says who can see it.
- **Structures** on a group's page also include what pilots reported to the structure list (`EveStructure`), matched on the owner's name.
- **Flies with** reads the group's bloc. A suggestion shows as "likely" until someone confirms it.
- **The first day**, when no group has a standing, an editor can start from the sides of the running campaign.
- An editor or Recon who opens a group that was never investigated queues it. Ordinary pilots, and assistants, create nothing by looking.
- A pilot's AI assistant reads and changes it with `get_affiliations`, `change_standing` and `save_group_record`, and asks a
  Diplomacy chief to make a coalition or change its alliances with `change_coalition`
  ([agent pilot sign-in](../auth/agent-pilot-sign-in.md#tools-that-change-something)).
- A **main alliance** can't fly under another one, and a group others are confirmed under can't get one: every reader takes blocs as one level.
- **Add group** beside the list's title finds a group, sets its standing and opens its page. It is for editors, as setting a standing is.
- The list ends with **No standing yet**: groups without a standing that have a record the viewer can see. Removing a group deletes its standing and keeps its records, so it moves there when it has any. Removed records are soft-deleted.

Who sees and does what (`access.py`, features in the [feature catalog](../auth/feature-catalog.md)):

| Pilot | Reads records for | Adds and changes |
| --- | --- | --- |
| In the alliance (`intel.standings`) | everyone | no |
| Recon (`intel.standings.recon`: the `intel.scouts` tribe group) | everyone, Fleet Commanders and Recon | adds structures, stagings, ship caches and notes, changes and removes their own, answers recommendations and takes back their own answer |
| Fleet Commanders (`intel.standings.fleet_commanders`) and the intel team (`intel.affiliations`) | everyone, Fleet Commanders and Recon | everything, also confirms who flies with whom |
| Diplomats (`intel.standings.diplomats`: the Diplomacy tribe group) | everyone, Fleet Commanders and Recon, Diplomats | everything, same |

Agreements have audiences of their own ([below](#agreements-and-blue-in-eve)). In code an editor is `Viewer.can_edit`; `Viewer.adds` and `Viewer.saves_for` say what a pilot can add and who for, and `can_change` and `change_refusal` decide on one record. The assistant tools ask the same functions. The audience `fleet_commanders` reads "Fleet Commanders and Recon": Recon reads everything saved for it, older notes included. Recon can't save for Diplomats, and can't change their own record once a Diplomat kept it for Diplomats.

A writer always sees their own records. A pilot who can't see a record gets **no hint that it exists**: read records only through `visible_records()`, and build counts, lines and search from its answer. On an enemy, a neutral group or one with no standing, pilots who can add them get an empty card for missing stagings and ship caches, which opens the form.

The review queue, a group's evidence and the members check moved to `/universe/affiliations/review/`, still for `intel.affiliations` only.

### Coalitions

Many alliances under one standing and one set of agreements. The design is in [docs/design/coalitions](../design/coalitions/README.md). Code:
`backend/intel/standings/coalitions.py` (making and changing them) and `members.py` (what the rest asks about them).

- A coalition is an `IntelEntity` of the kind `coalition`. Its `eve_id` is its own primary key: EVE knows nothing of it, so never send that id to
  ESI, zKillboard or the image server. Its standing and records are ordinary `IntelStanding` and `IntelRecord` rows. Its alliances are
  `IntelCoalitionMember` rows: 2 to 60, each alliance in one coalition at most, and the first one's logo is the coalition's.
- It isn't an `IntelBloc`. A bloc is a guess from kills and a coalition is what a person decided. Blocs only supply the alliances the form offers.
- **Its standing always counts.** An alliance in it has no standing or agreement of its own and can't get one: ask `members.standing_of`, never
  `IntelStanding`, for where we stand with a group. A standing it had before is kept unused and deleted when it leaves.
- **Joining** moves the agreements an alliance has to the coalition. The form names those the editor can see. One they can't see moves too, and
  no answer says so.
- **Leaving** leaves an alliance with no standing and no agreement. Its structures, stagings and notes were saved on it and stay there.
- **Breaking up** leaves every alliance without a standing. The coalition's agreements stay, with each alliance that was in it, and its other
  records go to the first alliance.
- Its page lists what is saved about it and about each of its alliances, with whose it is. Capitals and recommendations stay on each alliance's page.
- Editors make and change them. Assistants need a Diplomacy chief's approval, as leaving can't be undone.
- A form says which alliances it was opened with. When someone else changed them since, saving is refused.
- An agreement that moved doesn't go back when its alliance leaves. The app log says where it came from (`Agreement 12 of [34] moved to coalition 56`).
- Before a rollback to a release from before coalitions, break them all up: the older code can't list a group of that kind.

### Agreements, and blue in EVE

An agreement is a record with one or more groups (`IntelRecord.entity` and `parties`), so it shows on the page of each: find records with
`access.about(entity)`. Code: `backend/intel/standings/agreements.py`.

- **What each side promised** is in `we_promised` and `they_promised` (`promises.py`): what it doesn't shoot (everything, XL, L and M
  structures, drills, POCOs, miners, capitals), the regions where it stays out of the other's fights, and no warmongering. At least one side
  promised something. What kind of pact it is follows from that, and one agreement can be several. Anything else goes in the text, which is optional.
  The design is in [docs/design/agreements](../design/agreements/README.md).
- **Who sees it** is one of four audiences, `AGREEMENT_AUDIENCES` in `access.py`, each including the ones above it in this table. Agreements
  don't use the audiences of the other records, and those don't use these.

  | Saved for | Who reads it |
  | --- | --- |
  | `strategic` | Strategic FCs (`fleets.manage_any`), the alliance executor (`ALLIANCE_EXECUTOR_CHARACTER_ID`) and Diplomats |
  | `leaders` | the CEO and directors of each corporation in the alliance, not of Associates |
  | `members` | full members: community status active, so never a trial. Pilots on leave can't open Affiliations at all |
  | `alliance` | everyone who can open Affiliations |

  A Fleet Commander or the intel team can save one for pilots they aren't one of, and sees it as its writer only. There is no feature of its own
  for this: `Viewer.agreement_audiences` reads the roles above.
- It holds through its last day (`until`, EVE time) or until someone ends it. Ended ones are kept behind a link and can't be changed.
- The list has what **we** have to keep to with a group, joined over the active agreements the viewer can see (`we_promised`), and not what they promised.
- **Every agreement in one list** is `/universe/affiliations/agreements/` (`GET /api/intel/standings/agreements`): those that hold and the viewer can
  see, the one that ends first on top. Nothing there says that there may be more.
- `intel.tasks.read_alliance_contacts` stores our alliance's contacts (`IntelContactList`) every 15 minutes, but only while an
  agreement says a group should be blue. It uses a pilot of ours who granted `esi-alliances.read_contacts.v1` (Executor), the executor
  corporation's first.
- Editors, not Recon, get a warning on a group's page: **Not blue in EVE** when an agreement they see says so and our contacts don't, **Still blue in
  EVE** when that agreement ended. A corporation without a contact of its own is blue with its alliance, which the task asks EVE for. No warning for a friend who
  stays blue, when an agreement the viewer can't see keeps them blue, or when the contacts are older than six hours. On a coalition's page it
  names the alliances that differ.

### What they probably own, and where they fight

`intel.tasks.read_standing_groups` reads the kills and losses of every group with a standing once a day
(`backend/intel/standings/kills.py`), and of a group an editor or Recon opened without giving it one, for a week. It keeps a small
row per killmail (`IntelGroupKillmail`: ships for 35 days, moon drills, customs offices and skyhooks for 180) and stores
the result on `IntelGroupRead`: the systems they got their kills in, and the findings of the rules in
`backend/intel/standings/evidence.py`.

| We see | We recommend | When |
| --- | --- | --- |
| They lost a moon drill or skyhook | The same one, on that moon or planet | At once. Twice in one place is surest |
| They destroyed a customs office or drill | One of theirs in that spot | They had the most pilots on the kill, and didn't lose the spot later |
| Their pilots die at one station | A staging | 5 pilots on 5 days over 2 weeks. Not at gates, in trade hubs, or where 3 other groups we read keep dying. Near a moon or planet only where they have a structure that is saved for Fleet Commanders or everyone |
| Pilots die, then fly a new ship there within 25 minutes | A ship cache | 5 pilots on 3 days |
| A timer on the board | The structure | It names them, or names nobody and 8 of their pilots fought there within 45 minutes of it |
| A shared D-scan | The structure | Its name has two words of the group's name side by side |
| They hold the system | The jump bridge | In the 5 held systems where they are most active |

- Only editors and Recon get recommendations; others get no sign of them. Those from the timer board also need the timer board.
- **Confirm** saves it as an ordinary record with the audience the Add form starts with. **Not theirs** hides it. Both are kept in
  `IntelRecommendationDecision` and can be undone from the tab for a day. Undoing one brings back an earlier answer it replaced.
- After either answer, a structure destroyed later is new evidence and is recommended again. The other rules see the same
  events every day, so one answer to those stands.
- What the viewer already finds on the page isn't recommended. A record they may not see changes nothing for them.
- "Fights in" is for everyone. For a very busy group it counts fewer than 30 days, and says how many. A coalition's is counted from its
  alliances' kills (`fights.py`), each kill once, over the days all of them were read for.
- The alliances in a coalition are read like groups with a standing, never the coalition itself. Alliances that fly together in one don't make
  a station "busy" for each other.

## Reading it

`intel.affiliations.resolve` is the one lookup. `bloc_for(character_id=, corporation_id=, alliance_id=)` checks the pilot's own affiliation first, then their corporation's, then their alliance's. `bloc_for_group(kind, id)` does the same for one group.

- The whole live table is one map, cached for ten minutes. It is dropped on every write, and a cache outage reads the database instead.
- A bloc made by scoring only resolves once it has a live affiliation. One the intel team made or named always does.
- Pass `confirmed_only=True` where a guess must not appear.

Readers:

| Where | What | Shows suggested? |
| --- | --- | --- |
| Local summary (`intel/services/local.py`): desktop Intel window and `/dscan/<id>` | `blocs` (pilots per bloc and per group in it), `bloc` on each alliance row, `corporations` (pilots outside an alliance, by corp); `/dscan/<id>` also links `all_corporations` and `characters` to their alliance | yes, marked likely |
| Capital pings (`feed/helpers/capital_pings.py`) | `**Bloc:** <name> · N of M attackers` | no: pings are never edited |
| Battle reports (`GET /api/fleets/{id}/fights/{n}/report`) | `bloc` on each group, for viewers with `intel.view` | yes, marked likely |
| Members check (`GET /api/intel/affiliations/members`) | our pilots who keep turning up on another bloc's kills (militia kills excluded) | n/a |

## Sensitivity

The database is intel: it shows what we know about other groups. Access is split like this:
- Bloc names appear in the tools only for pilots who can see intel (`intel.view`).
- Anyone in the alliance sees which groups fly together on a group's page, also likely ones, without the evidence.
- The evidence behind a group's links also shows to Fleet Commanders and Diplomats, who confirm or reject them there. They can't decide about pilots, or correct a relation or a bloc.
- The review queue, pilots' evidence and the members check need `intel.affiliations`.
- The members check produces leads, not proof: a merc contract or a third party on the same brawl looks the same.

## Operations

- The work runs on the `intel` queue (`celery-intel` worker). See [the queue table](../architecture/celery-queues.md).
- To investigate a group now and print its top partners: `manage.py intel_investigate alliance 99004901`. Add `--score` to also suggest its bloc. The website's "Investigate now" queues it ahead of everything else instead.
- `manage.py intel_investigate` and the tasks need zKill. If zKill is down, the group is marked failed and retried six hours later; the months already read are kept.
