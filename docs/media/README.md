# Member media: videos and Shorts to YouTube, screenshots and Reels to Instagram, clips to TikTok

Trusted members send finished videos, screenshots and vertical clips on the site. Each one is checked against the specs,
can be reviewed by an agent, and is published only when a person approves it (a superuser or a Media Editor). Since
#3654 every post belongs to a **story**: one approval covers each channel's version (YouTube, Instagram, TikTok and a
Discord #news post) and the time each goes out. Videos upload to the alliance YouTube channel as **private** and go
public at their time by themselves, or wait for Make public when the approver keeps them private first. Screenshots post to the
alliance Instagram as one image or a carousel of up to 10. Clips post **directly** to the alliance TikTok account when
**Post TikTok clips directly** is on in the Publishing settings (admin), and otherwise go to its **drafts**, where the
account holder posts them from the TikTok app and a superuser pastes the post's link on the site (#3632).

Original recordings that should be kept go in the [footage library](footage-library.md), which has a bucket of its own.

The design and the reasons behind it: [member-uploads-design.md](member-uploads-design.md). This page is how it works
now.

## Pages

| Page | Who | What |
| --- | --- | --- |
| `/media/submit/` | `publishing.submit` (the Media Submitters group) | Choose video, Short (YouTube Shorts, TikTok and Instagram Reels from one upload), TikTok clip or screenshots, fill in the details, tick the terms, and the browser uploads the files straight to the bucket with a progress bar |
| `/media/submissions/` | The same | What you sent and where each one is: checking, waiting, denied with the note, published with the link |
| `/media/approvals/` (Publishing) | `publishing.approve` (superusers and the Media Editors group) | Three tabs. **To approve**: the queue of stories and one story with every channel's version side by side: a switch to leave a channel out, its time (EVE time), its copy, the agent's review and Instagram link warnings; then Approve and schedule, or Send back with a note. **Schedule**: the week (EVE time) with each story's channels per day and the Reddit rotation; a story's slot can be moved (its channels keep their spacing) or pulled back to To approve until it goes out. **Out**: what needs a hand (Make public or Discard a private video, the TikTok drafts' caption to copy and Mark as posted, Try again) and what went out, with each channel's link and how many times a person had to step in. Also in the Manage hub under Content |
| `/media/setup/` | `publishing.setup` (superusers) | The publishing setup: each step's state, Test buttons, Connect for YouTube, Instagram and TikTok, the Discord channels. Secrets are never shown or typed here |

## Shorts

A **Short** is one vertical 9:16 video of 3 seconds to 3 minutes, up to 300 MB, that goes out as a YouTube Short, a
TikTok and an Instagram Reel. On `/media/submit/?kind=short` a member uploads it once with a YouTube title and a
caption; the site makes one story with a channel for each platform that is linked (`video`, `clip` and `reel`), which
share the file. Each channel gets its own spec check (`specs.check_video`, `check_clip`, `check_reel`), and the file is
deleted only once no channel of the Short still needs it (`service.file_still_used`). It counts once against the daily
limit. An agent drafts a Short as a story with three `draft_post` calls (kinds `video`, `clip` and `reel`) from the
same link, or from the same `upload_keys` when it sent the file itself with `start_upload`.

A **Reel** (`SubmissionKind.REEL`) posts to Instagram as `media_type=REELS` from a signed link to the file, shared to
the feed too. Instagram fetches it and the reconciler publishes it once the container is `FINISHED`.

## Stories

A `Story` holds the title, where it came from (`origin_note`, `origin_link`), the Discord #news text and its time,
and the submissions that are its channel versions (one per kind). Agents make stories with `draft_story` and add
channels with `draft_post`; a member's upload gets a story of its own. `publishing/stories.py` holds the decisions:

- **Approve** (`approve`) names every waiting channel: on with its time and copy, or off (that channel is discarded and
  its files deleted). A channel with a future time becomes **scheduled**; one due now starts at once. Videos always
  upload now: as private with `publish_at` set (YouTube makes it public at the time), or private first with no
  `publish_at`. The Discord post needs `PublishingSettings.news_discord_channel_id` (the setup page).
- **Send back** (`send_back`) denies the story's channels with the note; the agent sees it in `list_schedule` and
  drafts it again as a new story.
- **Move** shifts every pending time by the same amount; **Pull back** returns what hasn't gone out to To approve.
- `publish_due` (every 5 minutes) starts the scheduled channels whose time has come and sends the due Discord posts
  through the outbox. Each claim checks the time again under a row lock, so a story moved or pulled back just before
  is left alone. A failed scheduled Make public clears the slot and waits for a person. It also gives a story to any
  submission made without one (during the deploy).
- **Closing:** a story whose channels were all decided one by one (Approve or Deny on one submission, the 30-day
  auto-deny) is approved or closed with them (`stories.settle`); an open story older than 30 days with nothing left to
  decide is closed (`close_stale`).

`human_touches` counts each time a person had to do more than approve: an edit to the copy, a move, a pull back,
Make public, Try again, Mark as posted. The Out tab shows it, so we can see whether the agents' drafts need less help.

## How a submission moves

```text
uploading -> checking -> waiting -> publishing -> private -> published     (video)
                     \-> failed_check   \-> denied          \-> discarded
          waiting -> scheduled -> publishing -> published                  (screenshots, clips: approved for later)
          waiting -> publishing -> published                               (screenshots)
                                \-> failed (Try again)
          waiting -> publishing -> drafted -> published                    (clip: Mark as posted)
                                           \-> discarded                   (Not posting it)
```

1. **Submit.** The site checks the rank, the terms, the file types and sizes and the daily quota (5 a day by
   default, `PublishingSettings.daily_submissions`), then returns one signed upload link per file
   (`publishing/service.py`, `create_member_submission`). The browser PUTs the files to the private B2 bucket
   (`frontend/app/src/helpers/media_upload.ts`, through `/api/media`) and says when it's done.
2. **Spec check** on the `media` queue (`check_submission`): ffprobe for videos (1080p or more, 16:9 or a 9:16 Short of
   3 minutes or less, bitrate, audio), ffprobe for clips (vertical 9:16, 720×1280 or more, 3 seconds to 3 minutes,
   24 to 60 fps, H.264 or HEVC, up to 500 MB; audio optional), Pillow for screenshots (16:9-ish, 1080p or more), then a frame sheet for videos
   and 1440 px sRGB JPEGs under 8 MB for Instagram. A failure deletes the files at once and tells the submitter which
   line failed. The specs are `publishing/specs.py` `DEFAULT_SPEC`, overridable with the `PUBLISHING_SPEC` setting.
3. **Waiting.** Approvers (superusers and Media Editors) get one Discord DM 15 minutes after the first arrival (batched), and a daily reminder
   while anything waits. An agent may add a review (below). After 30 days a waiting submission is denied
   automatically (with a warning at 23).
4. **Approve.** Video: a resumable upload to YouTube as private, in 32 MB chunks, resumed across runs from the session
   saved on the row (`upload_youtube`); then `check_youtube_processing` waits for YouTube to finish. Screenshots: one
   container per image (plus the carousel's), saved on the row before `media_publish`, so a retry never posts twice.
   Clip: a direct post or a draft upload to TikTok (Content Posting API; `upload_tiktok`). It is a direct post
   (`video.publish`) when `tiktok_direct_post` is on and the account was linked with `video.publish`. TikTok wants a
   person to choose each post's settings, so the approve form then shows, for a TikTok clip, the account it posts as
   and, with nothing preset: who can see it (only the options TikTok offers the account; `GET /tiktok/creator`),
   whether viewers may comment, duet and stitch (greyed out where the account turned one off), and a commercial
   content disclosure (our own brand, or a paid partnership, which can't be private), with TikTok's consent line. A
   clip isn't approved without a privacy choice. When TikTok won't let the account post right now, the form says so
   instead. At upload the site reads the creator info again, checks the choice is still offered and the clip isn't
   too long, and sends the approved caption, those choices, and TikTok's AI-generated label (`is_aigc`) from the
   submission's `ai_generated`. Any of those failing,
   or TikTok refusing the post (an unaudited app on a public account, a missing scope), sends the clip to the drafts
   instead and saves why on the post (`drafts_reason`). The draft upload (`video.upload`) carries no caption or
   label, so the caption template's ", AI-altered" is the only flag there. The file goes whole up to
   64 MB, else in 20 MB chunks with the last taking the rest. The publish_id is saved before the first chunk; a retry
   asks TikTok about it first, so a clip TikTok has is never sent again, and an expired upload address starts a new
   upload. `check_tiktok_status` moves a draft to **In TikTok drafts** once TikTok says it sent it to the account's
   inbox, deletes the file and tells superusers. A public direct post is **Posted** once TikTok gives its post id: the
   link is saved, the member gets a DM and the TikTok Discord channel an announcement. A private one (and a public one
   TikTok gives no id for within a day) is **On TikTok, waiting for its link** and waits like a draft: someone makes it public in
   the app and pastes the link.
5. **Make public** (videos) sets the video public and keeps embedding on, so it plays in Discord and on other sites
   (YouTube turns embedding off when an update of the video's status leaves it out); only after YouTube confirms are
   the files deleted and the video announced in Discord through the official account's creator sync. **Discard** deletes the private video on YouTube
   and the files. **Mark as posted** (clips): TikTok doesn't say when a draft is posted, so a superuser posts it from
   the app with the caption the approvals page shows (inbox uploads can't carry one), pastes the post's tiktok.com
   link, and the member gets a DM and the TikTok Discord channel an announcement. **Not posting it** closes it with a
   note to the member; the draft stays in the app until someone deletes it there. Drafts left 14 days are flagged to
   superusers once.
6. **Retention:** nothing is kept once a post is published, denied, discarded or failed the check. A daily sweep deletes
   files older than 30 days that belong to no open submission. The bucket's lifecycle rule removes deleted (hidden)
   versions after a day and cancels unfinished uploads after a day.

The submitter gets a DM at each decision (`notifications/types/publishing.py`). Instagram and TikTok posts are
announced in their Discord channels through the outbox.

## Who approves

The **Media Editors** group (made by migration `0004_story_backfill_and_groups`) has `publishing.approve_submission`:
its members approve, schedule, move and pull back stories. Setup (`publishing.setup`, `publishing.manage_setup`) and
the sign-in warnings stay with superusers. The **Media Submitters** group is made by the same migration and wired to
`publishing.submit` by `sync_pilot_features`.

## Agents

Agents review, draft and propose times; they can never approve or publish. Tools and keys: [agent-media-access.md](../auth/agent-media-access.md).
The checklist they follow is the `media-review` skill (`.claude/skills/media-review/SKILL.md`).

## Post stats

`read_post_stats` keeps the numbers of every YouTube and Instagram post the site published (#3677,
`publishing/stats.py`). TikTok, Reddit, Discord and posts made by hand aren't read.

- **What:** views, likes and comments; on Instagram also reach and saves. Each is a `PostStats` row per post per EVE day,
  the day's last read, so growth is kept. An empty number wasn't given (likes hidden, comments off, insights not
  granted); it isn't 0. Instagram's own numbers can lag by up to 48 hours.
- **When:** the task runs every four hours and reads the posts that are due: every run for a post's first 7 days, daily
  until 90 days, then weekly.
- **Instagram insights:** views, reach and saves need `instagram_manage_insights`. Until the configuration has it and the
  account is linked again, only likes and comments are stored; the setup page says so, and one refused call a run
  notices when it is granted.
- **Failures** are never retried at once. One about a single post is saved on it (`stats_error`). An expired sign-in, a
  rate limit or an outage ends that platform's run, is shown on the setup page, and the posts stay due for the next run.
  That alone doesn't mark the platform's setup step undone, because posting may still work; a sign-in Google refuses
  does.
- **Reading them:** the `post_stats` agent tool ([agent-media-access.md](../auth/agent-media-access.md)), or Post stats in
  the Django admin.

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
   and is refused; its permissions are `instagram_basic`, `instagram_content_publish` and, for post stats,
   `instagram_manage_insights`), and the account under "Generate access tokens". The maintainer sets `INSTAGRAM_APP_ID`
   and `INSTAGRAM_APP_SECRET` (App settings, Basic) and `INSTAGRAM_CONFIG_ID` (the configuration's ID). Press
   **Connect**, sign in and choose only the alliance account. The token belongs to the business portfolio and has no
   refresh; `refresh_instagram_token` checks it weekly and tells superusers when it needs linking again.
6. **TikTok** (optional; the page is ready without it). On TikTok for Developers, make an app with Login Kit and the
   Content Posting API (Direct Post on), add the scopes `user.info.basic`, `video.upload` and `video.publish`, the
   privacy and terms links
   (`/legal/privacy/`, `/legal/terms/`), a verified domain, and the redirect URI the page shows
   (`/api/publishing/tiktok/callback`), and submit it for TikTok's review. The maintainer sets `TIKTOK_CLIENT_KEY` and
   `TIKTOK_CLIENT_SECRET` from the **production** app: a sandbox key (it starts `sb`) only reaches the sandbox's test
   users, and the setup page says so. Press **Connect** and sign in as the alliance account; connect again after
   adding `video.publish`. Until TikTok's Direct Post audit passes, direct posts can only be private (and TikTok may
   refuse them for a public account, which sends clips to the drafts), so leave `tiktok_direct_post` off until then,
   or choose Only the account when approving. Access tokens last hours and are
   refreshed when needed and daily (`refresh_tiktok_token`, which also stores the new refresh token TikTok issues
   each time); the refresh token lasts about a year and superusers are warned 14 days before it ends.
7. **Discord channels.** Type the channel IDs for YouTube, Instagram and TikTok announcements and press Save. The YouTube one
   is the official channel's creator account channel (`docs/creators/official-accounts.md`).
8. **Submitters.** Put the Thinkspeak Media submitter rank's members in the `Media Submitters` group, or wire another
   group to the `publishing.submit` feature (`docs/auth/feature-catalog.md`).
9. **Agent reviews.** In the Django admin, turn on Agent media settings, then tick **Can review media** on a review
   key. Superusers signed in to the pilot MCP with the admin scope have the tools without a key.

The redirect URLs default to `{AGENT_MCP_BASE_URL}/api/publishing/{youtube|instagram|tiktok}/callback`; override with
`PUBLISHING_YOUTUBE_REDIRECT_URL`, `PUBLISHING_INSTAGRAM_REDIRECT_URL` and `PUBLISHING_TIKTOK_REDIRECT_URL`.

## Operations

| Task | Schedule | What |
| --- | --- | --- |
| `reconcile_publishing` | every 10 min | Restarts uploads and posts that stopped; marks one failed after 20 attempts (cron monitored) |
| `check_youtube_processing` | every 10 min | Moves an uploaded video to private-and-ready |
| `media_worker_heartbeat` | every 5 min | The setup page's worker step |
| `remind_superusers` | daily 17:05 | One DM while anything waits for a person; a private video with a publish time doesn't count |
| `auto_deny_stale` | daily 04:25 | Warns at 23 days, denies at 30 |
| `sweep_orphan_files` | daily 04:45 | Deletes files no open submission, after action report or fleet screenshot uses, after 30 days (cron monitored) |
| `refresh_instagram_token` | Mondays 05:15 | Checks the Instagram sign-in still works (cron monitored) |
| `check_tiktok_status` | every 10 min | Moves an uploaded clip to In TikTok drafts, or fails it with TikTok's reason |
| `refresh_tiktok_token` | daily 05:35 | New TikTok tokens; warns 14 days before the sign-in ends (cron monitored) |
| `flag_stale_tiktok_drafts` | daily 16:10 | Tells superusers once about a draft left 14 days |
| `read_post_stats` | every 4 hours, at :20 | Reads views, likes and comments of the posts that are due |
| `publish_due` | every 5 min | Starts scheduled posts and sends due Discord #news posts (cron monitored) |

A stuck upload: Try again on the approvals page, or check `Submission.publishing_error` in the admin. A video
uploaded twice can't happen: the session URI is saved on the `YouTubePost` row before any bytes are sent, and the
reconciler resumes it. Unlinking a platform on the setup page deletes its token; posting stops until someone connects
again.
