# Member media: videos to YouTube, screenshots to Instagram

Trusted members send finished videos and screenshots on the site. Each one is checked against the specs, can be
reviewed by an agent, and is published only when a superuser approves it. Videos go to the alliance YouTube channel as
**private** first; a superuser watches the processed video and then makes it public. Screenshots post to the alliance
Instagram as one image or a carousel of up to 10.

The design and the reasons behind it: [member-uploads-design.md](member-uploads-design.md). This page is how it works
now.

## Pages

| Page | Who | What |
| --- | --- | --- |
| `/media/submit/` | `publishing.submit` (the Media Submitters group) | Choose video or screenshots, fill in the details, tick the terms, and the browser uploads the files straight to the bucket with a progress bar |
| `/media/submissions/` | The same | What you sent and where each one is: checking, waiting, denied with the note, published with the link |
| `/media/approvals/` | `publishing.approve` (superusers) | Watch the video or see the exact JPEGs, read the agent's review, edit the title, description and tags or the caption, then Upload as private, Post to Instagram or Deny. Private videos get Make public or Discard; failed posts get Try again. Also in the Manage hub under Content |
| `/media/setup/` | Superusers | The publishing setup: each step's state, Test buttons, Connect for YouTube and Instagram, the Discord channels. Secrets are never shown or typed here |

## How a submission moves

```text
uploading -> checking -> waiting -> publishing -> private -> published     (video)
                     \-> failed_check   \-> denied          \-> discarded
          waiting -> publishing -> published                               (screenshots)
                                \-> failed (Try again)
```

1. **Submit.** The site checks the rank, the terms, the file types and sizes and the daily quota (5 a day by
   default, `PublishingSettings.daily_submissions`), then returns one signed upload link per file
   (`publishing/service.py`, `create_member_submission`). The browser PUTs the files to the private B2 bucket
   (`frontend/app/src/helpers/media_upload.ts`, through `/api/media`) and says when it's done.
2. **Spec check** on the `media` queue (`check_submission`): ffprobe for videos (1080p or more, 16:9 or a 9:16 Short of
   3 minutes or less, bitrate, audio), Pillow for screenshots (16:9-ish, 1080p or more), then a frame sheet for videos
   and 1440 px sRGB JPEGs under 8 MB for Instagram. A failure deletes the files at once and tells the submitter which
   line failed. The specs are `publishing/specs.py` `DEFAULT_SPEC`, overridable with the `PUBLISHING_SPEC` setting.
3. **Waiting.** Superusers get one Discord DM 15 minutes after the first arrival (batched), and a daily reminder
   while anything waits. An agent may add a review (below). After 30 days a waiting submission is denied
   automatically (with a warning at 23).
4. **Approve.** Video: a resumable upload to YouTube as private, in 32 MB chunks, resumed across runs from the session
   saved on the row (`upload_youtube`); then `check_youtube_processing` waits for YouTube to finish. Screenshots: one
   container per image (plus the carousel's), saved on the row before `media_publish`, so a retry never posts twice.
5. **Make public** (videos) sets the video public; only after YouTube confirms are the files deleted and the video
   announced in Discord through the official account's creator sync. **Discard** deletes the private video on YouTube
   and the files.
6. **Retention:** nothing is kept once a post is published, denied, discarded or failed the check. A daily sweep deletes
   files older than 30 days that belong to no open submission. The bucket's lifecycle rule removes deleted (hidden)
   versions after a day and cancels unfinished uploads after a day.

The submitter gets a DM at each decision (`notifications/types/publishing.py`). Instagram posts are announced in the
Instagram Discord channel through the outbox.

## Agents

Agents review and draft; they can never approve or publish. Tools and keys: [agent-media-access.md](../auth/agent-media-access.md).
The checklist they follow is the `media-review` skill (`.claude/skills/media-review/SKILL.md`).

## Setting it up

Open `/media/setup/` as a superuser. Each step says what is missing. The person-only parts:

1. **Storage (Backblaze B2).** Make a private bucket and an application key limited to it. Paste the CORS rules and
   the lifecycle rule the setup page shows into the bucket. The maintainer sets `PUBLISHING_B2_ENDPOINT`,
   `PUBLISHING_B2_REGION`, `PUBLISHING_B2_KEY_ID`, `PUBLISHING_B2_APPLICATION_KEY` and `PUBLISHING_B2_BUCKET` in
   production for `app`, `celery-beat` and `celery-media`. Then press **Test**: it writes, reads and deletes a file and
   checks CORS allows the site.
2. **Encryption key.** The maintainer runs the command the page shows and sets `PUBLISHING_ENCRYPTION_KEYS` (newest
   first, comma-separated; MultiFernet, so an old key can stay while tokens are re-saved). Tokens are encrypted at rest.
3. **Media worker.** Deploy with `docker compose -f docker-compose-prod.yml up -d --remove-orphans` so the
   `celery-media` service starts (built with ffmpeg, `-Q media --concurrency 3`). The step turns green when its
   heartbeat is fresh and ffmpeg answers.
4. **YouTube.** In Google Cloud, on the existing OAuth client: add the redirect URI the page shows
   (`/api/publishing/youtube/callback`), add the scopes `youtube.upload` and `youtube.force-ssl`, and set the consent
   screen to In production. Then press **Connect** and sign in as the channel's owner.
   *Differs from the design:* `force-ssl` is needed as well as `upload`, because `upload` alone can't change a video's
   privacy or delete it.
5. **Instagram.** Switch the account to professional. Create a Meta app in a business portfolio with the Instagram API
   use case: new apps only offer **API setup with Unified login** (Facebook Login for Business with a configuration;
   "API setup with Instagram login" is gone, and its app IDs get "Invalid platform app"). Add the redirect URL the page
   shows to the configuration (its token type must be "System-user access token"; a user token ends within hours
   and is refused), and the account under "Generate access tokens". The maintainer sets `INSTAGRAM_APP_ID`
   and `INSTAGRAM_APP_SECRET` (App settings, Basic) and `INSTAGRAM_CONFIG_ID` (the configuration's ID). Press
   **Connect**, sign in and choose only the alliance account. The token belongs to the business portfolio and has no
   refresh; `refresh_instagram_token` checks it weekly and tells superusers when it needs linking again.
6. **Discord channels.** Type the channel IDs for YouTube and Instagram announcements and press Save. The YouTube one
   is the official channel's creator account channel (`docs/creators/official-accounts.md`).
7. **Submitters.** Put the Thinkspeak Media submitter rank's members in the `Media Submitters` group, or wire another
   group to the `publishing.submit` feature (`docs/auth/feature-catalog.md`).
8. **Agent reviews.** In the Django admin, turn on Agent media settings, then tick **Can review media** on a review
   key. Superusers signed in to the pilot MCP with the admin scope have the tools without a key.

The redirect URLs default to `{AGENT_MCP_BASE_URL}/api/publishing/{youtube|instagram}/callback`; override with
`PUBLISHING_YOUTUBE_REDIRECT_URL` and `PUBLISHING_INSTAGRAM_REDIRECT_URL`.

## Operations

| Task | Schedule | What |
| --- | --- | --- |
| `reconcile_publishing` | every 10 min | Restarts uploads and posts that stopped; marks one failed after 20 attempts (cron monitored) |
| `check_youtube_processing` | every 10 min | Moves an uploaded video to private-and-ready |
| `media_worker_heartbeat` | every 5 min | The setup page's worker step |
| `remind_superusers` | daily 17:05 | One DM while anything waits |
| `auto_deny_stale` | daily 04:25 | Warns at 23 days, denies at 30 |
| `sweep_orphan_files` | daily 04:45 | Deletes files no open submission uses, after 30 days (cron monitored) |
| `refresh_instagram_token` | Mondays 05:15 | Checks the Instagram sign-in still works (cron monitored) |

A stuck upload: Try again on the approvals page, or check `Submission.publishing_error` in the admin. A video
uploaded twice can't happen: the session URI is saved on the `YouTubePost` row before any bytes are sent, and the
reconciler resumes it. Unlinking a platform on the setup page deletes its token; posting stops until someone connects
again.
