# Share the fight

Every fleet asks its pilots for a video, their combat logs and screenshots (issue #3809). There is no reward and no review: it just asks. The approved screens and why they look as they do are in [../design/share-the-fight/](../design/share-the-fight/README.md).

## What pilots see

- **Before and during the fleet** the page has **Capture the fight**: how to record ([Record a Fight](https://my.minmatar.org/learning/guides/record-a-fight/)) and how to take a screenshot. Both Discord pings have a `CAPTURE` line.
- **"Fleet comms may be recorded and posted publicly."** is on that card, on both pings, and on `/voice` before anyone connects.
- **After the fleet** the page has **Share the fight** on its Overview. Each picture opens its form. What the pilot has shared gets a tick, and the card goes away once they shared all three.
- **Media** is a tab that appears with the first thing shared: videos, screenshots, and how many combat logs.
- **Combat log** is a tab for whoever may read one: damage done and taken, the hardest hits, the fight over time, pilots and weapons. A logistics pilot sees repairs in place of damage done. With several logs, the pilots are at the top. A log opens there right after it is shared, and every other link to one leads there (`/fleets/history/<id>/?log=<log>#combat-log`).
- **"Fleet over. Share the fight."** goes to the channel of the start ping, ten minutes after the fleet ends (or 35, when no killmail had reached us by then), with a button for each form (`/fleets/history/<id>/?share=video`, `log` or `screenshots`).

## The rules

| | |
| --- | --- |
| Who is asked | Pilots tracked in the fleet, its FC and its managers. With nobody tracked, everyone who can see the fleet |
| Who can share | Anyone who can see the fleet, once it has started. Not from a cancelled fleet |
| Who sees it | Anyone who can see the fleet |
| Combat logs | Only the count. The pilot, the FC and the SRP team can read a log. One without a fleet can't be opened (#4246) |
| Limits | 10 videos and 30 screenshots per pilot and fleet; 10 logs at a time |
| Who can take it off | The pilot who shared it, the fleet's managers, and the media team (`publishing.service.approvers`) |
| The Discord post | Once per fleet, only when something died, never with a mention. Not for private or cancelled fleets |

**Ask to be muted or removed** is on every video for everyone but the pilot who shared it. It sends `fleets.media_request` to that pilot, the FC and the media team, once per pilot and video. It changes nothing by itself: someone mutes the video or removes it.

## How it works

- **Videos** are YouTube links. `backend/fleets/helpers/youtube_check.py` asks YouTube's oEmbed whether the video opens, while the pilot waits ([limits](../architecture/external-limits.md#youtube)). A private or missing video is refused. When YouTube doesn't answer, the video is accepted without a title.
- **Screenshots** are scaled to 2560 px in the browser (`frontend/app/src/helpers/image_upload.ts`, shared with the after action report) and go straight to the private bucket as JPEGs of 5 MB at most. They are on the fleet once the pilot presses Share, after the server has checked size and type. `publishing.tasks.sweep_orphan_files` deletes the files nothing uses. Without a bucket the page doesn't ask for screenshots.
- **Combat logs** use the combat log analyzer (`backend/combatlog`), one call for each. The browser reads whose log it is and its times. A phone has no logs, so there it offers to send the pilot the link by Discord (`fleets.log_link`).
- **The Discord post** is queued when the fleet closes (`backend/fleets/helpers/media_ask.py`, task `fleets.tasks.ask_fleet_for_media`), and `EveFleet.share_asked_at` keeps it to one.
- What was shared is in `EveFleetMedia`, requests in `EveFleetMediaRequest`.

## API

| Endpoint | |
| --- | --- |
| `GET /api/fleets/{id}/media` | What was shared, and what the viewer has shared. Screenshot links last ten minutes |
| `POST /api/fleets/{id}/media/videos` | Share a video; `check: true` only looks at the link |
| `POST /api/fleets/{id}/media/screenshots/upload` | A signed link to upload one screenshot |
| `POST /api/fleets/{id}/media/screenshots` | Put uploaded screenshots on the fleet |
| `POST /api/fleets/{id}/media/log-link` | Send the viewer the link to the combat log form |
| `POST /api/fleets/{id}/media/{media_id}/request` | Ask to be muted or removed |
| `DELETE /api/fleets/{id}/media/{media_id}` | Take it off the fleet |
