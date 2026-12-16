# Battle reports (`/brs`)

Our own battle report tool (issue #3570). A report lives at `/brs/<slug>`, an eight-character id, and anyone with the link can open it unless the creator made it members-only.

## Building one

Pilots with `fleets.view` (the website's New report gate) create reports at `/brs/new/` from any mix of:

- **Systems and time**: up to 10 fights in the API (3 on the form), each up to 5 systems and 6 hours, starting within the last 90 days, and 10 systems across all fights.
- **A link**: a zKillboard related link or a br.evetools report link. The window comes from `campaigns.services.battle_reports` (zKill related is the hour either side; br.evetools reads the page's preview).
- **Killmails**: ids, zKillboard kill links or ESI killmail links, one or more a line, up to 2000. These can be any age.

`POST /api/brs` checks the sources (`battlereports/services/sources.py`) and queues `battlereports.tasks.build_battle_report` on the `intel` queue. The build (`battlereports/services/build.py`):

1. pulls each window from zKillboard into the feed (`backfill_system_window`) and reads it back as snapshot rows;
2. looks up pasted ids the feed lacks (zKillboard for the hash, then ESI), at most 200 a build, one a second;
3. keeps rows from the previous build the feed has since purged, so a rebuild only adds mails;
4. stores names for pilots, groups, ships and systems, and at most 3,000 rows.

Every ESI read spends the shared `killmail` budget (`eveonline/esi_budget.py`); when it runs out the build stops reading ESI. The numbers are in `docs/architecture/external-limits.md`. A pilot has at most 5 reports building, a report rebuilds at most every 10 minutes, and a build still running after 6 hours (the task's `expires`, or a lost worker) reads as failed so it can be rebuilt.

The snapshot rows are the fleet battle report's format (`fleets.helpers.fights.battle`), stored on the report because the feed purges mails after 30 days. When zKillboard stops answering part way, or the ESI budget or a cap stops the build, the report is ready but marked `incomplete`, and the page asks for a rebuild.

## Sides

Sides are worked out from the snapshot (`battlereports/services/report.py`) and cached per saved version of the report. The automatic split is the fleet report's `assign_sides`: side A holds Minmatar Fleet and BUILD pilots, or the most involved group when we weren't there.

The creator can save any number of sides (up to 12), each with a name, and put every alliance or corporation on one. Saved sides are `[{name, groups: [ids]}]`. A group they don't name (a mail a rebuild added) keeps its automatic side, or the last side when there are fewer. "Back to automatic sides" clears them.

## API

| Method | Path | Who |
| --- | --- | --- |
| `GET` | `/api/brs` (`?mine=true`) | anyone; members also see members-only reports |
| `POST` | `/api/brs` | `fleets.view` |
| `GET` | `/api/brs/preview` | `fleets.view`: feed counts for a window before building |
| `GET` | `/api/brs/{slug}` | anyone for public reports; members-only answers 403 signed out, 404 to non-members |
| `PATCH` | `/api/brs/{slug}` | creator or `battlereports.manage`: title, description, visibility, sides |
| `POST` | `/api/brs/{slug}/rebuild` | creator or `battlereports.manage` |
| `DELETE` | `/api/brs/{slug}` | creator or `battlereports.manage` (soft delete) |

Titles, descriptions and side names pass the profanity check (`app.profanity`), since they show in link previews.

## Website

- `/brs/`: Recent and Mine.
- `/brs/new/`: the form.
- `/brs/<slug>`: side rows (the logo of each side's biggest group, pilots, ISK lost), the activity strip, then Pilots, Ships and Timeline. With more than two sides, chips pick which sides the Pilots and Ships views compare. `partials/brs_report_component` re-renders the report after the creator's edit or rebuild, and polls while it builds.
