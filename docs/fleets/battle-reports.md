# Battle reports (`/brs`)

Our own battle report tool (issue #3570). A report lives at `/brs/<slug>`, an eight-character id, and anyone with the link can open it unless the creator made it members-only.

## Building one

Pilots with `fleets.view` (Alliance, Associate and Militia by default; the website's New report gate) create reports at `/brs/new/` from any mix of:

- **Systems and time**: up to 10 fights in the API (3 on the form), each up to 5 systems and 6 hours, starting within the last 90 days, and 10 systems across all fights.
- **A link**: a zKillboard related link or a br.evetools report link. The window comes from `campaigns.services.battle_reports` (zKill related is the hour either side; br.evetools reads the page's preview).
- **Killmails**: ids, zKillboard kill links or ESI killmail links, one or more a line, up to 2000. These can be any age.

`POST /api/brs` checks the sources (`battlereports/services/sources.py`) and queues `battlereports.tasks.build_battle_report` on the `intel` queue. The build (`battlereports/services/build.py`):

1. pulls each window from zKillboard into the feed (`backfill_system_window`) and reads it back as snapshot rows;
2. looks up pasted ids the feed lacks (zKillboard for the hash, then ESI), at most 200 a build, one a second;
3. keeps rows from the previous build the feed has since purged, so a rebuild only adds mails;
4. stores names for pilots, groups, ships and systems, and at most 3,000 rows.

Every ESI read spends the shared `killmail` budget (`eveonline/esi_budget.py`); when it runs out the build stops reading ESI. The numbers are in `docs/architecture/external-limits.md`. A pilot has at most 5 reports building, a report rebuilds at most every 10 minutes, and a build still running after 6 hours (the task's `expires`, or a lost worker) reads as failed so it can be rebuilt.

The snapshot rows are the fleet battle report's format (`fleets.helpers.fights.battle`), stored on the report because the feed purges mails after 30 days. When zKillboard stops answering part way, one system's zKill walk raises (a bad ESI body, a deadlock storing a mail: logged to Sentry), or the ESI budget or a cap stops the build, the report is ready from the mails the feed holds but marked `incomplete`, and the page asks for a rebuild. Only an error outside the walk (reading the feed, naming, the save) fails the build.

## Sides

Sides, and the region all the report's systems are in (`region`), are worked out from the snapshot (`battlereports/services/report.py`) and cached per saved version of the report (`battlereports:sides:v2:{id}:{updated_at}` and `battlereports:region:v1:{id}:{updated_at}`, one hour, `SIDES_CACHE_SECONDS` in `battlereports/endpoints/serializers.py`). The automatic split is the fleet report's `assign_sides`: side A holds Minmatar Fleet and BUILD pilots, or the most involved group when we weren't there.

Each side also says who it is to us (`stance`, `report.side_stances`): `us` holds Minmatar Fleet (else BUILD), `them` is the side on the most mails against it, and any other is `other`, allies included. The page paints us blue, them red and the others neither (`side_colors` in `frontend/app/src/helpers/brs.ts`). When we weren't there every side is `other` and the colors go by position.

A report made from a campaign battle (below) is named once, after its first build: `campaigns.services.battle_report_link.name_sides` saves Minmatar Fleet (FL33T and BUILD), Allies (the campaign's ally parties), the enemy (the campaign's enemy parties, "<biggest> bloc" when there are several), and every other group as "<name> (third party)", clustered by its automatic side. An alliance the campaign doesn't list is never an ally. The one exception is an NPSI battle: the unlisted groups on our automatic side become "<biggest> (NPSI)". From then on the sides are saved sides like any other, so staff can edit them, and a rebuild keeps them.

The creator can save any number of sides (up to 12), each with a name, and put every alliance or corporation on one. Saved sides are `[{name, groups: [ids]}]`. A group they don't name (a mail a rebuild added) keeps its automatic side, or the last side when there are fewer. "Back to automatic sides" clears them.

On the report itself the creator moves one group at a time with « » (`PATCH` with `move: {group, side}`, `report.move_group`). The move saves at once and keeps every other group where the report shows it. Moving from the automatic split saves it with blank names, so the automatic names stay automatic until the creator renames a side.

## Campaign battles

Every battle on a campaign's Battles tab links "View ›" to its report. The first open makes it: `POST /api/campaigns/{slug}/battles/{id}/report` (`campaigns/endpoints/post_battle_open_report.py`, `services/battle_report_link.open_report`) creates a report from the battle's systems (up to 5) and time (2 minutes either side, cut into 6-hour fights, 10 system-windows at most), titled "<campaign> · <system>" ("Upcoming Campaign · <system>" and members-only while the campaign is undisclosed; `retitle_reports` renames them when the disclosure changes), with no creator, and links it on `CampaignBattle.battle_report`. Later opens return the same slug; `GET /api/campaigns/{slug}/battles` sends it as `battle_report_slug`. Making one takes `fleets.view`, a battle whose last kill is 30 minutes old (`BATTLE_GAP`: before that it is still regrouped every sweep), and sources that pass the /brs checks (`sources.clean`: 90 days, known systems). These reports have no creator, so the per-pilot cap doesn't hold them: at most 5 campaign reports build at once across every pilot (`battle_report_link.MAX_BUILDING`, 429 past it). Opening one that exists only takes reading the campaign. Naming the sides runs after the build's ready save; a failure there is logged and leaves the automatic sides. The website's `/campaigns/<slug>/battles/<id>/report/` calls it and redirects to `/brs/<slug>/`, asking a signed-out visitor to log in first.

## API

| Method | Path | Who |
| --- | --- | --- |
| `GET` | `/api/brs` (`?mine=true`) | anyone; members also see members-only reports |
| `POST` | `/api/brs` | `fleets.view` |
| `GET` | `/api/brs/{slug}` | anyone for public reports; members-only answers 403 signed out, 404 to non-members |
| `PATCH` | `/api/brs/{slug}` | creator or `battlereports.manage`: title, description, visibility, sides, or one group `move` |
| `POST` | `/api/brs/{slug}/rebuild` | creator or `battlereports.manage` |
| `DELETE` | `/api/brs/{slug}` | creator or `battlereports.manage` (soft delete) |
| `POST` | `/api/campaigns/{slug}/battles/{id}/report` | anyone who reads the campaign opens an existing report; making one takes `fleets.view` |

Titles, descriptions and side names pass the profanity check (`app.profanity`), since they show in link previews.

## Website

- `/brs/`: Recent and Mine.
- `/brs/new/`: the form.
- `/brs/<slug>`: laid out like br.evetools. An untitled report is "Battle in {place}": its one system, else the region all its systems are in (`region` in the API), else "Multiple Locations". Under the title are the system, the time window (ET), duration, ISK destroyed and pilots. At the top right are links to the same fight on br.evetools (`brtools_url`: the linked report, else br.evetools' related page for the busiest system and hour) and zKillboard (`zkill_url`). Then come the tabs: Involved (each team's pilots, with every hull a pilot reshipped into shown in the order flown, joined by arrows), Summary (every ship type with its class, how many flew and died and the ISK lost, switchable to classes and to sorting by how many flew), Timeline (each team's losses in the order they died), Damage (pilots by damage dealt) and Composition (alliances and their corporations). Every tab starts with the same block per team, in equal columns: "Team A (52)" with its pilot count, ISK lost, efficiency, ships lost and damage, then its groups, which scroll past five and a half rows so a team with many groups doesn't push its rows below the other team's. Fighters are left out of pilots' hulls and the Summary. With more than two teams, an A B C… picker chooses which. `partials/brs_report_component` re-renders the report after the creator's edit, « » move or rebuild, and polls while it builds.
- Link previews: the page title is the report's title. The description gives the date, time window, ISK destroyed and pilots for public reports, and nothing for members-only ones.
