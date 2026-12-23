# After action reports

The FC writes the after action report (AAR) of a finished fleet on the site, and the bot posts it in #aars (issue #3789).

## Writing one

- **Write the AAR** is on the finished fleet's page for its FC and fleet managers (`fleets.helpers.access`, the same rule as editing the fleet). It opens `/fleets/history/<id>/aar/`.
- The headings are the ones #aars already used: Prologue, Battle report, Learnings (Went well, Next time) and Closing. Only the prologue is required.
- The site fills in the battle report's moments: when the fleet formed, and each fight with its system, ships killed and ships lost. Those numbers follow the killmails until the report is read (`current_moments` in `backend/fleets/helpers/aar.py`). A moment without words shows its numbers. The FC can add moments and remove any.
- **Make a battle report** asks which fights go in and starts a [battle report](battle-reports.md) from their time windows. It counts against the FC's daily battle reports. Made while writing, it goes on the AAR at once, in place of the one there. Made from the fleet's list of fights, it only goes on a draft that has none.
- `@` names a pilot who was in the fleet. The page highlights the name; Discord tags the pilot when their Discord account is linked.
- Screenshots (ten at most) are scaled to 2560 px and sent as JPEGs straight from the browser to the private bucket, 5 MB at most each. Uploads that never end up on a report are swept by `publishing.tasks.sweep_orphan_files`.
- A draft saves itself. Nobody but the people who can write it can read it. A posted report changes only when the FC presses Save changes.
- Two people can have the editor open. Each open editor has a random id, and `saved_in` says which saved last: a save over words the editor never showed is refused, and the page keeps what was typed.

## In #aars

`fleets.tasks.sync_fleet_aar_post` (fast lane) keeps one forum thread the same as the report; the work is in `backend/fleets/helpers/aar_post.py`.

- The thread is called what the report is called, "YYYY-MM-DD Objective" unless the FC changes it.
- Editing a posted report edits the bot's own messages. It never posts a second thread.
- A message holds 2,000 characters, so a long report continues in more messages in the thread. The screenshots (20 MB together; the rest are only on the site), battle report card and Fleet page button go on the last one.
- Only the FC and the pilots the report names are pinged, whatever the text says.
- The fleet's `aar_link` is set to the thread.

| What happens | What the site does |
| --- | --- |
| Discord is down or rate limits us | The task tries again |
| Discord refuses the post, or may have made it without answering | `discord_state` is `failed`; the FC sees it and saving again retries |
| Someone deletes one of the later messages | The next save sends the rest again |
| Nobody sent it within an hour (a lost task) | The page says it couldn't be posted; saving again retries |
| Someone deletes the thread | `discord_state` is `gone`; the report stays on the site and is not posted again |

Private fleets, fleets only a group can see, and fleets of a campaign that isn't announced never reach #aars: `site_only` in `aar.py` decides, and the button says Publish. When such a fleet is opened to the alliance later, nothing is posted until someone opens the report and presses Post to #aars. Deleting a fleet leaves its thread in Discord.

## Reports written in Discord

A report posted by hand in #aars still works: **Link an AAR from Discord** on the writing page stores its link, and the fleet's Overview shows it.

## The finished fleet's page

**Overview** has what was destroyed and lost, the report, the fights and the largest kills. **Participants** has the ships flown and lost, who flew each role, and every pilot along the fleet's time. SRP, invites and settings show to the people who use them. Old links to `#aar`, `#fights`, `#kills` and `#ships` open the tab that has it now.

## API

| Endpoint | |
| --- | --- |
| `GET /api/fleets/{id}/aar` | The posted report; 404 until it is posted |
| `GET /api/fleets/{id}/aar/draft` | The report for its editor, filled in when there is none |
| `PUT /api/fleets/{id}/aar` | Save; `post: true` posts it |
| `POST /api/fleets/{id}/aar/battle-report` | A battle report of the picked fights |
| `POST /api/fleets/{id}/aar/images` | A signed link to upload one screenshot |
