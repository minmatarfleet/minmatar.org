# Member media uploads: design

**Status:** proposal, not built. No issue yet. Drafted 17 Dec 2026 for review by the Pulse chiefs and the site
maintainers. Prices were checked on 17 Dec 2026; each one has its source in section 10.

Trusted alliance members upload screenshots and short clips on my.minmatar.org. The files go into a private Backblaze
B2 bucket. An automatic pipeline rejects clear fails, publishes clear passes, and sends everything in between to a
Pulse review queue. Approved files are served through Cloudflare. Pulse can then post approved media to the
alliance's Instagram, YouTube and TikTok accounts. The site also tracks everything those accounts publish, whether it
was posted from the site or by hand in the app, so it can announce new posts in Discord and do other things with them.

Each point is tagged with where it comes from:

- **[spec]**: from the request.
- **[proposal]**: a design call for review.
- **[verify]**: a vendor fact to re-check before building. Vendors changed several of these during 2025 and 2026.

## 01 Decisions in short

| Topic | Proposal |
| --- | --- |
| Who can upload | **[spec]** Trusted members only, to start. **[proposal]** Uploads start with a hand-picked group that Pulse chooses (Phase 2 in section 12). Phase 5 opens them to every member whose community status is `active` (not trial, on leave or alumni). |
| Where files live | **[spec]** One private B2 bucket. **[proposal]** Uploads land under an intake/ prefix. Approval copies the file to a published/ prefix. Nothing under intake/ is ever served. |
| How files get there | **[proposal]** The browser uploads straight to B2 with a short-lived presigned PUT URL. nginx caps request bodies at 10 MB (`proxy/reverse_proxy.conf`), so 20 MB images and videos can't go through the API. |
| Delivery | **[spec]** Through Cloudflare. **[proposal]** A Cloudflare Worker on a media subdomain signs requests to the private bucket and serves only published/. |
| Moderation | **[spec]** Clear fails are rejected, clear passes are published, and everything in between goes to review. **[proposal]** In order: file checks, a known-CSAM hash check, OpenAI's free moderation model, then Claude Haiku 5.5 with an EVE-aware rubric (on-topic, real-life personal details, OPSEC, hate symbols). Audio is transcribed and moderated as text. Thresholds start in shadow mode, where every file goes to a person. |
| Reviewers | **[spec]** Pulse chiefs. **[proposal]** A new pilot feature with `tribe_chief` scope on the Pulse tribe, plus Thinkspeak members if the chiefs want help (open question 3). |
| Social publishing | **[spec]** Instagram (single images, galleries, Reels), YouTube (Shorts, videos), TikTok (short videos). **[proposal]** A person presses Publish (or schedules) every post. Nothing goes to a social account automatically. |
| Tracking what's published | **[spec]** Ingest the alliance accounts' posts and notify Discord. **[proposal]** Extend the creators app, which already does this for the official YouTube and Reddit accounts: add Instagram and TikTok as providers, and link each synced post back to the upload it came from. |
| Cost | About $1 a month at small volume and about $28 a month at busy volume, with every platform API free. Section 09 has the breakdown. |

## 02 The whole flow

```text
 member                site (Django + Celery)                       B2 (private)          Cloudflare
 ──────                ──────────────────────                       ────────────          ──────────
 pick file ──► POST /uploads: feature check, daily quota ──► presigned PUT ──► intake/<uuid>
 PUT file  ───────────────────────────────────────────────────────────────────► intake/<uuid>
 "done"    ──► POST /uploads/<id>/complete ──► media queue:
                 1 file checks (HEAD size, magic bytes, Pillow / ffprobe, duration)
                 2 normalise: strip EXIF/GPS, re-encode, thumbnails, frames
                 3 known-CSAM hash check ──► match: quarantine path (§05), stop
                 4 classifiers (OpenAI moderation, Claude rubric, transcript)
                 5 decide ─┬─ clear fail  ──► rejected, member told why
                           ├─ clear pass  ──► copy to published/ ─────────────────► Worker serves
                           └─ in between  ──► review queue ──► Pulse decides
 Pulse     ──► composer: pick approved media ──► platform render ──► publish (a person clicks)
                                                                     ├─► YouTube upload
                                                                     ├─► Instagram container + publish
                                                                     └─► TikTok Direct Post
 hourly    ──► creators sync pulls every post on the official accounts ──► link to SocialPost
                 ──► Discord announcement (outbox), member notified, /alliance/content
```

## 03 Upload rules

**[spec]** The request gives the limits as examples: 20 files a day, images under 20 MB, videos under 2 minutes.
**[proposal]** Values to start with, held in settings so they can change without a deploy:

| Limit | Value | Why |
| --- | --- | --- |
| Files per member per rolling 24 hours | 20 | From the request. Counted from upload rows, the same database-count pattern as `backend/freight/endpoints/post_freight_discount_quote.py`. That endpoint only counts, so here the check takes a `select_for_update` lock on the member's quota row, which stops two uploads at once from both getting through. |
| Files waiting for review per member | 10 | So one member can't fill the review queue. |
| Image types and size | JPEG, PNG and WebP, up to 20 MB and 8,000 px on the long edge | Checked from the file's magic bytes, never its extension. GIF and HEIC are left out at first (open question 9). |
| Video types and size | MP4, MOV and WebM; up to 2 minutes (checked with ffprobe); up to 300 MB | 300 MB fits 2 minutes of 1080p60 game capture and matches Instagram's Reels limit. |
| Monthly storage per member | 3 GB | Caps cost if a member uploads only long, high-bitrate clips. |
| Presigned URL life | 15 minutes, one object key, content type and length signed | **[verify]** whether B2 enforces a signed `Content-Length` on PUT. Either way, step 1 runs HEAD on the object and deletes it if it is over the limit. |

When a member uploads, they also answer:

- a title and an optional caption;
- whether they made it themselves (required);
- whether it is AI-generated or altered (feeds the platforms' AI labels);
- whether Minmatar Fleet may post it to its social accounts, and how to credit them (character name, or no credit).

The licence text is open question 6.

## 04 Architecture

### Components

| Component | Where | Notes |
| --- | --- | --- |
| New Django app for media | backend | Upload, moderation, review and social post models; endpoints one file each; tasks on its own queue. |
| B2 client | backend | S3-compatible API through boto3, which the backend doesn't use yet. Two application keys: the backend's, limited to this bucket, and the Worker's, read-only on published/. B2 does not support browser POST uploads to presigned URLs, so uploads use presigned PUT **[verify]**. |
| Media worker queue | `docker-compose-prod.yml` | Its own Celery service at concurrency 1 to 2, with replicas taken from an existing service rather than added. Workers are killed at 3 GB (`docs/architecture/external-limits.md`). ffmpeg runs as a separate process with `-threads` and output resolution capped, a subprocess `timeout=`, and Celery `soft_time_limit`. It installs only in that worker's image or build target, not the shared backend image. The pipeline is a chain of idempotent tasks (probe and normalise, hash check, classify, decide), each with `exclusive=` per upload. A slow AI vendor or a 429 then never holds a transcode slot, and the next sweep retries it. Publishing and token refresh run on a different queue from transcodes (for example `community`, beside the creators sync), so a scheduled post never waits behind a video backlog. |
| Cloudflare Worker | Cloudflare | Backblaze's documented pattern for private buckets: sign each request with SigV4 (aws4fetch), allow only published/, and set `Cache-Control: public` so Cloudflare caches the response. |
| Media subdomain | DNS | For example media.minmatar.org. The zone has to be on Cloudflare for Workers custom domains and the CSAM tool (open question 1). |
| Frontend | `frontend/app` | Upload page, My uploads, review queue, publish composer and a gallery. Everything uses htmx and Rust components. The upload itself is a browser PUT to B2, the one place this design needs client JavaScript: a small, isolated uploader (section 11). |

### Data model (sketch)

- **MediaUpload**: uploader; kind (image or video); intake and published object keys; size, MIME type, width, height
  and duration; sha256 and a perceptual hash; title, caption, credit and AI-altered flag; consent flags with the licence
  version; status.
  - Statuses: awaiting upload, processing, rejected (auto), in review, approved, rejected, withdrawn, removed,
    quarantined.
  - It uses soft delete (`MinmatarSoftDeleteModel`).
- **MediaModeration**: one row per classifier run, with provider, model and version, raw scores (JSON), verdict and
  latency. Thresholds can then be re-tuned from history.
- **MediaReview**: reviewer, decision, reason code, note and time. This follows `RedditPostChangeRequest` in
  `backend/reddit/models.py` and its review router.
- **SocialPost**: platform and format (IG image, carousel or Reel; YouTube Short or video; TikTok video); ordered media
  items; caption; scheduled time; who approved it; status; external ID, URL and error.
- **Official account credentials**: **[proposal]** reuse `CreatorAccount` on the `minmatar-fleet` service user
  (`backend/creators/official.py`), which already holds the official YouTube link. Add `instagram` and `tiktok`
  providers and the publishing scopes, and encrypt the token columns. Today they are plaintext (`backend/creators/models.py`). Section 07 explains why.

### Access (pilot features)

Every check goes through `require_feature` (`backend/groups/helpers/feature_access.py`). There are no `has_perm`
checks.

| Feature | Scope | Who |
| --- | --- | --- |
| Upload media | `affiliation` (alliance), with trial, on leave and alumni denied; until Phase 5 it uses `auth_group` for a hand-picked group | Members |
| Review media | `tribe_chief` on the Pulse tribe (and optionally `tribe_membership` on a Pulse group) | Pulse chiefs |
| Publish to social accounts | `tribe_chief` on Pulse, or a named Pulse group | Pulse chiefs, or whoever they choose |
| Take down published media | Same as review | Pulse chiefs |

Each new feature needs a row in `docs/auth/feature-catalog.md` and a gate in `frontend/app/src/json/feature_gates.json`.

## 05 Moderation pipeline

### Steps

1. **File checks** (no external calls). HEAD the object for its size. Read the magic bytes. Open images with Pillow:
   verify them and reject decompression bombs. Run ffprobe on videos: duration 120 seconds or less, a known container
   and codec. In production, all parsing of uploaded files runs under a subprocess timeout and Celery's
   `soft_time_limit`. Tests wrap it in `time_limit()` (`backend/app/testing.py`). A failure here is a clear fail with a plain reason ("This file is 2:41 long. Videos can be up to
   2:00.").
2. **Normalise.** Re-encode every file. Images become WebP or JPEG with EXIF and GPS stripped. Video becomes H.264/AAC
   MP4 with faststart, and its metadata is stripped. This removes location data members may not know is there and
   defeats polyglot files. The originals are deleted after re-encoding, unless open question 10 decides to keep them.
   The step also makes thumbnails and samples video frames (one every 2 seconds, plus scene changes, at 768×432).
3. **Known-CSAM hash check.** Microsoft PhotoDNA Cloud Service is free for approved organisations; apply in Phase 0.
   It checks images and video frames before any AI service sees the file. On a match, the normal flow stops (see
   "Suspected CSAM" below). Hive and Thorn Safer cover video hashing too, but only on enterprise contracts. Until
   PhotoDNA is approved, the mitigation is the trusted-member limit (risk R1).
4. **Classifiers.**
   - **OpenAI `omni-moderation-latest`** is free. It returns 0–1 scores on images for sexual, violence,
     graphic violence and self-harm, and on text for those plus hate and harassment. Run it on the image or on each
     frame, and on title, caption and transcript. OpenAI warns that scores shift when the model is upgraded, so store
     the model version.
   - **Claude Haiku 5.5** applies an EVE-aware rubric to the image or a frame sheet, with the caption and transcript.
     It returns structured JSON:
     - `on_topic`: EVE, Minmatar Fleet or alliance life.
     - `real_world_personal_info`: faces, real names, addresses, phone numbers, emails or Discord handles visible in a
       screenshot.
     - `opsec`: fleet comps, intel channels, structure timers or doctrine fits visible in a window (open question 8).
     - `hate_symbols`, `real_world_gore`, `sexual`, `spam_or_rmt`: RMT, ISK-selling or third-party ads.
     - `copyright_music`: music identified in the audio.
     - `confidence` and a reason.

     A labelled sample of 200–300 past screenshots calibrates its confidence. Borderline results can be re-run on Sonnet
     5.5 for about 20× the cost.
   - **Audio.** Transcribe with gpt-transcribe ($0.0045 a minute) or AWS Transcribe. The transcript goes through text
     moderation and the profanity list in `backend/app/profanity.py`. Slurs in voice comms are the main thing it catches.
   - **Optional second opinion: AWS Rekognition `DetectModerationLabels`** has the best hate-symbol taxonomy. At about
     $0.001 an image or frame, it becomes the largest single cost at busy volume. Add it only if review shows Claude
     missing hate symbols.

### The decision

| Outcome | Rule ([proposal]; the thresholds live in settings, not in this public doc) |
| --- | --- |
| **Clear fail: auto-reject** | Any of: step 1 fails; it duplicates a file Pulse already rejected (perceptual hash); OpenAI sexual or graphic violence at or above a high threshold on any frame; Claude flags real-world sexual content, gore or hate symbols with high confidence. The member sees the reason. Pulse can see auto-rejects and overturn them. |
| **Clear pass: publish** | All of: every OpenAI score below a low threshold on every frame and the text; Claude says on-topic with no flags and high confidence; no audio flags; the uploader has at least 5 approved uploads and no rejections in 90 days. |
| **In between: review queue** | Everything else, including every `opsec`, `real_world_personal_info` or `copyright_music` flag. Those are judgement calls, not violations. |

**Shadow mode first.** For the first few weeks, the decision is recorded but every file goes to review. Auto-reject
and auto-publish switch on only after 200 or more reviewed files show the AI matching reviewers on clear cases, with no
file it would have auto-published that a reviewer rejected. Auto-publish also stays off for videos until there is a
separate measurement for them. Short shots can fall between sampled frames (risk R4).

### Suspected CSAM

- The file goes to `quarantined`. It is never shown to Pulse reviewers or sent to any AI service, and it is held under
  B2 Object Lock legal hold. US law (18 U.S.C. §2258A) asks providers to preserve it for a year once reported.
- The uploader's upload access is suspended.
- One named person, the site operator (open question 2), is notified out of band.
- That person files the NCMEC CyberTipline report. Cloudflare's tool does not report for you.
- US law has no duty to scan, but there is a duty to report on actual knowledge. This needs advice from someone
  qualified, not this doc.

### Cloudflare CSAM Scanning Tool: does it apply?

**Partly. It is a backstop after publishing, not a gate.**

- It is free on every plan. It needs a verified notification email, and since 2025 no NCMEC credentials.
- It fuzzy-hashes **images in Cloudflare's cache** on a zone you proxy. It sees approved images once the Worker serves
  and caches them. It never sees files under intake/, so it can't stop anything before approval.
- No source says it scans video.
- On a match it blocks the URL and sends a daily email. **It does not file the NCMEC report.** The operator does.
- **Recommendation:** turn it on for the media zone (it costs nothing), and rely on PhotoDNA before publishing.

## 06 Review workflow

- **Queue page** (Pulse chiefs). Oldest first, showing:
  - the media, served through a presigned GET that lasts 5 minutes, because intake/ is never public;
  - the uploader and their history (approved, rejected, last 90 days);
  - each classifier's flags and reasons in plain words;
  - the transcript for videos.
- **Actions:**
  - **Approve**: copy to published/, show in the gallery.
  - **Approve, site only**: never offered to the social composer.
  - **Reject** with a reason code: off-topic, personal information, OPSEC, NSFW, hate, copyright, low quality, other,
    plus an optional note.
  - **Escalate**: flag for a second chief. Every action is audited, as creator moderation already does in
    `backend/creators/moderation.py`.
- **Notifications:**
  - Reviewers get one message in a Pulse review channel through the Discord outbox (`backend/discord/outbox.py`) when
    the queue goes from empty to non-empty, and a daily reminder while anything is older than 48 hours. They don't get
    one per file.
  - Members get a DM through `notify_user` (`backend/notifications/service.py`) when a file is approved or rejected,
    with the reason. Their preferences and rate limits apply.
- **Appeals.** A member can ask once for a rejected file to be re-reviewed, and a different chief decides.
- **Takedown.** A chief or the member (withdraw) can remove a published file:
  - delete `published/<key>`;
  - purge it from Cloudflare's cache through the API;
  - mark the row `removed`;
  - if the file was used in social posts, list them so a person can delete them on the platforms (section 07).
- **Service level.** A target of 48 hours. Files in review for 14 days expire as "not reviewed". The member can upload
  again, and the expiry counts against nobody.

## 07 Publishing to Instagram, YouTube and TikTok

### The rule

Every public post is tier 4 in `docs/operations/reversibility.md`: people see it, and deleting it doesn't take that
back. So **a person approves the exact post every time**: the media, the caption, the account and the time. The
composer can schedule a post, and a Celery task publishes it at that time. Nothing posts because a file was
auto-approved. Only media whose uploader allowed social use is offered. Scheduled posts don't use Celery `eta` or
`countdown`: a message held past Redis's one-hour visibility timeout is redelivered and skipped. Instead, a
beat sweep runs every minute (with `expire_seconds`) and publishes the `SocialPost` rows that are due, with
`exclusive=` per post so no post goes out twice. Instagram container-status polling makes bounded retries
(`self.retry(countdown=60)`, at most 5).

### Formats

| Platform | Format | Input | How the API takes it | Limits **[verify]** |
| --- | --- | --- | --- | --- |
| Instagram | Single image | 1 approved image | Container (`image_url`), then `media_publish` | JPEG only, 8 MB, aspect 4:5 to 1.91:1, 320–1440 px wide. The site renders a JPEG at that ratio, with crop chosen in the composer. |
| Instagram | Gallery (carousel) | 2–10 images or videos | Child containers (`is_carousel_item`), then a parent `CAROUSEL` container | Meta's page now says up to 20 items; plan for 10. Every item is cropped to the first item's ratio, and only the parent has a caption. |
| Instagram | Reel | 1 video | `media_type=REELS` with `video_url` or a resumable upload | 3 s to 15 min, 9:16, H.264/AAC, moov atom first, 300 MB |
| YouTube | Short | 1 video, vertical or square | `videos.insert`, resumable | No API flag: up to 3 minutes and square or vertical makes it a Short. All our videos are 2 minutes or less. |
| YouTube | Video | 1 landscape video | `videos.insert` | The 2-minute upload cap limits this to short videos. Longer edits need a Pulse-only upload path (open question 11). |
| TikTok | Video | 1 video | Content Posting API Direct Post (`FILE_UPLOAD` or `PULL_FROM_URL`) | 3 minutes for every creator. Call `creator_info` before each post and use only the privacy levels it returns. |

Platform renders (crop, transcode, captions) are made on the media queue and stored under published/social/. That way
Instagram and TikTok can fetch them by URL from the media subdomain. The file is already public because it was
approved, so no extra exposure is created. TikTok's `PULL_FROM_URL` needs the domain verified with a DNS TXT record,
and photo posts are pull-only.

### Per-platform facts that shape the build

- **Instagram:**
  - It needs a professional (Business or Creator) account linked to a Facebook Page, plus a Meta app with the Instagram
    product.
  - An app that posts only to an account its own admins manage needs Standard Access: no App Review and no Business
    Verification **[verify]**.
  - The limit is 100 API posts a rolling 24 hours, though one section still says 50; assume 50. A carousel counts as 1.
  - Tokens last 60 days and must be refreshed before they expire. An expired token can't be refreshed, and someone has
    to sign in again.
- **YouTube:**
  - Changed in 2025–2026 **[verify]**: uploads now have their own bucket of 100 a day. Since 2 Nov 2026, uploads from
    unaudited projects are no longer locked to private.
  - The Google OAuth consent screen must be **in production**. In "Testing", refresh tokens die after 7 days.
  - The official channel's existing link has `youtube.readonly` only (`backend/creators/oauth.py`). An owner must
    re-link it with `youtube.upload` added.
  - Set `privacyStatus`, `selfDeclaredMadeForKids` and `containsSyntheticMedia` explicitly.
- **TikTok:** the hard one.
  - Unaudited apps can post only to a private account, as `SELF_ONLY`, for at most 5 users. Public posting needs
    TikTok's audit.
  - The audit requires a posting screen a person uses: the creator's nickname; a privacy choice with no default;
    comment, Duet and Stitch toggles, off by default; a commercial-content disclosure; the Music Usage Confirmation
    consent; a preview; and an explicit consent click.
  - The composer's TikTok screen must follow TikTok's guidelines exactly. That fits "a person approves every post".
  - Apps may not add watermarks or logos.
  - About 15 posts per creator per day.
  - Access tokens last 2 hours and refresh tokens 180 days, and each refresh returns a new refresh token **[verify]**.
  - Start the audit early. Until it passes, TikTok can be "send to drafts" (Upload mode) **[verify that this is allowed
    unaudited]**, and someone finishes the post in the app.

### Credentials

- **[proposal]** One official `CreatorAccount` per platform, holding both the read scopes (for tracking) and the
  publish scopes. Only superusers link them, as today.
- Token columns are encrypted at rest. Publishing tokens can post as the alliance, and today's plaintext columns are
  acceptable only for read scopes.
- Encryption is a new pattern (section 11). It covers every member's creator account, not only the official ones, so
  it follows expand-then-contract across releases (`docs/architecture/deploys.md`):
  1. add the encrypted columns;
  2. write both, and read the encrypted column first;
  3. backfill;
  4. read only the encrypted column;
  5. drop the plaintext columns a release later.
- The key lives in the host's environment, with a rotation runbook. Plaintext tokens stay in existing database backups
  until those age out.
- Refresh tasks: Instagram weekly on beat. TikTok and YouTube refresh on use, under an `exclusive=` lock per account,
  because TikTok returns a new refresh token on every refresh and two refreshes at once would invalidate the stored
  one. Each has a Sentry
  cron monitor, and failures alert Pulse chiefs a week before an Instagram token would lapse.

### Deleting posts

YouTube's API can delete videos. For Instagram and TikTok, assume deletion is manual in the app **[verify]**. The
takedown flow lists every post that used the file and gives each one a link.

## 08 Tracking what the alliance accounts publish

**[spec]** The site should know about everything posted on the alliance's accounts, so it can notify Discord channels
or do other things.

**This mostly exists already.** The creators app keeps the official YouTube and Reddit accounts on the `minmatar-fleet`
service user, as `docs/creators/official-accounts.md` describes:

- `sync_creator_media` polls them every hour (`backend/app/settings_celery.py`);
- `backend/creators/announce.py` posts each new item once to the account's Discord channel through the outbox;
- `import_creator_posts` puts them on /alliance/content.

**[proposal]** Extend it rather than build a second ingest:

1. **Add Instagram and TikTok providers** to the creators clients:
   - Instagram: read `/<ig-user>/media` (id, media type, permalink, caption, timestamp, thumbnail), using the same token
     as publishing (`instagram_business_basic`).
   - TikTok: `video.list` with the `user.info.basic` and `video.list` scopes **[verify the review those scopes need]**.
   - YouTube already syncs.
2. **Link posts to uploads.** Publishing records the external ID the platform returns and creates the creator item at
   once, so the announcement isn't an hour late. The hourly sync then also catches posts made by hand in the apps. When
   a synced item matches a `SocialPost`:
   - mark it published;
   - DM the member whose media was used ("Your screenshot is on Instagram");
   - show "Posted to Instagram, YouTube" on the media's page.
3. **Routing to Discord.** Today each account has one Discord channel. **[proposal]** Allow a list of channels per
   account, for example #media-feed for everything and a corp channel when the post credits one of its pilots. Never
   ping roles. Paced through the outbox.
   - Add a new routing table alongside the existing field, and keep the old field until a later release.
   - Record each announcement per (item, channel), so the instant record made on publish and the hourly sync never
     post twice.
4. **"Other things", later:** pull view and like counts for a monthly Pulse report, and feed them into the town hall
   numbers. Out of scope for v1.
5. **Faster than hourly, optional.** YouTube offers free push notifications for new uploads (PubSubHubbub), which would
   be a new inbound webhook. Instagram's webhooks don't cover new media from the account itself **[verify]**. Hourly
   polling plus instant records for posts we make is enough for v1.

This part doesn't depend on uploads, carries little risk, and can ship first (section 12, Phase 1).

## 09 Cost

### Volume assumptions

- **Small:** 25 uploaders; 300 files a month (250 images of about 4 MB, 50 videos of about 60 s and 50 MB); 5,000
  media views a day; 20 social posts a month.
- **Busy:** 150 uploaders; 3,000 files a month (2,400 images of about 5 MB, 600 videos of about 90 s and 90 MB);
  100,000 views a day; 150 social posts a month.
- **Stored files:** re-encoded files and thumbnails add about 30%. Originals are deleted after re-encoding.
- **Storage growth:** about 4.5 GB a month (small) and 86 GB a month (busy).

### Per-file AI cost (Claude prices from the API pricing table)

| File | Tokens | Cost |
| --- | --- | --- |
| Image on Haiku 5.5 | About 2,000 input tokens (an image downscaled to about 1,120 px is about 920 tokens, plus about 1,000 of rubric) and 150 output | About $0.0003 |
| One minute of video on Haiku 5.5 | 30 frames × 448 tokens + rubric ≈ 14,500 input | About $0.0016 |
| Escalation to Sonnet 5.5 | — | About $0.0055 an image, $0.03 a video minute |

Assume 10% of files are escalated to Sonnet.

### Monthly estimate

| Line | Small | Busy (month 12) | Notes |
| --- | --- | --- | --- |
| B2 storage | $0 at month 1; $0.31 at month 12 (55 GB) | $0.53 at month 1; **$7.09** at month 12 (≈1 TB) | $6.95/TB-month, first 10 GB free |
| B2 egress and API calls | $0 | $0 | Egress to Cloudflare is free. The media worker's downloads to the host (about 70 GB a month busy) fit the free allowance of 3× stored data. Class A, B and C calls are free **[verify the "standard usage" terms]** |
| Cloudflare plan | $0 (Free) | $0 (Free) | Pro is $20–25 a month and isn't needed |
| Cloudflare Workers | $0 (about 50k requests a day, under the free 100k) | **≈ $11** (Paid $5 + 20M requests over the 10M included × $0.30 per million) | A Worker runs on every request, cache hit or not. Assumes about 10 requests per view (a gallery page loads thumbnails), so 1M requests a day at busy volume. Fewer if thumbnails are sprite sheets or the gallery pages |
| Cloudflare CSAM Scanning Tool | $0 | $0 | Free |
| PhotoDNA | $0 | $0 | Free once approved |
| OpenAI moderation | $0 | $0 | Free |
| Claude Haiku 5.5 | $0.16 | $2.16 | Prices above |
| Claude Sonnet 5.5 escalations (10%) | $0.30 | $4.02 | |
| Transcription (gpt-transcribe) | $0.23 | $4.05 | $0.0045 a minute |
| Instagram, YouTube and TikTok APIs | $0 | $0 | All free |
| **Total** | **≈ $1** | **≈ $28** | Anthropic needs a $5 minimum credit purchase |
| *Optional:* AWS Rekognition on images and frames | +$1.75 | +$29.40 | $0.001 per image; 1,500 and 27,000 frames |
| *Optional:* third-party scheduler instead of building publishing | Buffer ≈ $15 (3 channels) / Ayrshare $149 | same | Buffer's API support for TikTok and YouTube video is unconfirmed |

### Not on the bill, but real

- **CPU on the production host.** Transcoding 900 video minutes a month is a few CPU-hours, on its own queue.
- **Reviewer time.** At busy volume with 30% going to review, that is about 900 files a month, or 30 a day.

### Alternatives costed and not chosen

| Alternative | Cost | Why not |
| --- | --- | --- |
| Cloudflare R2 instead of B2 | $18.50/TB-month | 2.7× B2's storage price, and B2's egress to Cloudflare is already free |
| Cloudflare Images | $5 per 100k stored, $1 per 100k delivered | Adds no moderation, and isn't needed at these volumes |
| Cloudflare Stream | $5 per 1,000 minutes stored, $1 per 1,000 delivered, no free tier | About $54 a month for storage alone at busy volume by month 12 |

## 10 Sources (all checked 17 Dec 2026)

Where a page gave its own date, it is shown; otherwise the page has none.

- **Backblaze B2:**
  - Pricing: <https://www.backblaze.com/cloud-storage/pricing>.
  - The $6 to $6.95 change took effect on 1 May (the year is not stated; the pricing page shows the new price):
    <https://www.backblaze.com/blog/?p=112830>.
  - Transactions: <https://www.backblaze.com/cloud-storage/transaction-pricing>.
  - S3 API and presigned URLs (page dated 2025-12-10): <https://www.backblaze.com/docs/cloud-storage-s3-compatible-api>.
  - Private bucket through Cloudflare (page dated 2026-06-26, marked stale):
    <https://www.backblaze.com/docs/cloud-storage-deliver-private-backblaze-b2-content-through-cloudflare-cdn>.
  - Object Lock: <https://www.backblaze.com/docs/en/cloud-storage-object-lock>.
- **Cloudflare:**
  - Plans: <https://www.cloudflare.com/plans/network-cdn/>.
  - Workers (2026-12-08): <https://developers.cloudflare.com/workers/platform/pricing/>.
  - Images (2026-12-08): <https://developers.cloudflare.com/images/pricing/>.
  - Stream (2026-10-27): <https://developers.cloudflare.com/stream/pricing/>.
  - R2 (2026-12-15): <https://developers.cloudflare.com/r2/pricing/>.
  - CSAM Scanning Tool (2026-05-01): <https://developers.cloudflare.com/cache/reference/csam-scanning/>, and the 2025-09-24
    update: <https://blog.cloudflare.com/a-simpler-path-to-a-safer-internet-an-update-to-our-csam-scanning-tool/>.
- **Child safety:**
  - 18 U.S.C. §2258A: <https://www.law.cornell.edu/uscode/text/18/2258A>.
  - PhotoDNA: <https://www.microsoft.com/en-us/photodna/cloudservice>.
  - Google Content Safety API: <https://protectingchildren.google/tools-for-partners/>.
  - Hive: <https://thehive.ai/apis/csam-detection>.
- **Moderation:**
  - OpenAI moderation: <https://developers.openai.com/api/docs/guides/moderation>.
  - OpenAI pricing: <https://developers.openai.com/api/docs/pricing>.
  - AWS Rekognition (AWS price list, 2026-09-11): <https://aws.amazon.com/rekognition/pricing/>.
  - AWS Transcribe (price list, 2026-11-21): <https://aws.amazon.com/transcribe/pricing/>.
  - Google Vision: <https://cloud.google.com/vision/pricing>.
  - Google Video Intelligence: <https://cloud.google.com/video-intelligence/pricing>.
  - Azure Content Safety (Retail Prices API): <https://prices.azure.com/api/retail/prices>.
  - Sightengine: <https://sightengine.com/pricing>.
- **Claude:**
  - Pricing: <https://platform.claude.com/docs/en/about-claude/pricing>.
  - Vision and image tokens: <https://platform.claude.com/docs/en/build-with-claude/vision>.
  - Usage policy (effective 2026-12-08): <https://www.anthropic.com/legal/aup>.
- **Instagram:**
  - Content publishing: <https://developers.facebook.com/docs/instagram-platform/content-publishing/>.
  - App Review: <https://developers.facebook.com/documentation/instagram-platform/app-review>.
  - Token refresh: <https://developers.facebook.com/docs/instagram-platform/reference/refresh_access_token/>.
- **YouTube:**
  - Revision history: <https://developers.google.com/youtube/v3/revision_history>.
  - Quota costs: <https://developers.google.com/youtube/v3/determine_quota_cost>.
  - Quota and compliance audits: <https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits>.
  - What counts as a Short: <https://support.google.com/youtube/answer/15424877>.
- **TikTok:**
  - Getting started: <https://developers.tiktok.com/doc/content-posting-api-get-started>.
  - Direct Post: <https://developers.tiktok.com/doc/content-posting-api-reference-direct-post>.
  - Content sharing guidelines: <https://developers.tiktok.com/doc/content-sharing-guidelines>.
  - Media transfer: <https://developers.tiktok.com/doc/content-posting-api-media-transfer-guide>.
  - Token management: <https://developers.tiktok.com/doc/oauth-user-access-token-management>.
- **Schedulers:**
  - Buffer: <https://buffer.com/pricing>.
  - Ayrshare: <https://www.ayrshare.com/pricing/>.

## 11 Repository rules that apply before building

| Rule | What it needs here |
| --- | --- |
| A significant feature needs a design or a person's sign-off (`.claude/rules/issues.md`, enforced by `scripts/check_issue.py`) | This doc is the architecture, not the screens. Before the upload page, review queue, composer and gallery are built, each issue links a Claude design (wireframe) or records a person's sign-off with their GitHub handle and reason. An agent can't sign off. The tracking work (section 08) is backend plus Discord and can be marked "Nothing visible". |
| Architecture review on the plan, then on the diff (`.claude/skills/architecture-review/SKILL.md`) | The plan's result is below under "Architecture". Each pull request repeats it on its diff. |
| A new pattern needs a person's justification and a row in `docs/architecture/patterns.md` | Eight new patterns, listed under the table. A person writes why the existing patterns can't be used, with their handle, and an agent records their words. |
| New shared Rust components (`.claude/rules/pull-requests.md`) | An uploader and a media viewer are likely. Each needs a person's justification, or must reuse an existing component. |
| Pilot features, not `has_perm` | New feature codes, catalog rows and frontend gates (section 04). |
| Tier 4 actions need a person (`docs/operations/reversibility.md`) | Social posts are approved one by one. The first live posts and the TikTok audit submission are done by a person. |
| Celery standards (`backend/app/task_base.py`, `backend/app/queues.py`) | `AppTask`; a new queue routed by name prefix; beat entries with expiry; cron monitors on token refresh. |
| Discord only through the outbox, never in a web request | Review-channel alerts and announcements use `backend/discord/outbox.py`; DMs use `notify_user`. |
| Tests never reach the network; uploaded input is parsed under `time_limit()` | B2, OpenAI, Anthropic and the platforms are faked in tests. |
| Test plan (`docs/testing/verification.md`) | Each behaviour in sections 03–08 (quota edges, a 2:01 video, EXIF stripped, each decision outcome, takedown purge, token refresh) gets a named test, written first with the `verify-feature` skill. |
| Public repository | No bucket names, keys, thresholds or reviewer channel IDs in the repo; they go in settings and private operations notes. Security findings never go in docs. |
| Docs | A current doc for the feature, listed in `docs/README.md`. `docs/architecture/external-limits.md` entries for B2, Cloudflare, OpenAI and Anthropic (with each account tier's rate limits against the busiest hour of frame calls), Meta, Google and TikTok. The new queue in `docs/architecture/celery-queues.md`, `dev.sh` and the root README. Rows in `docs/auth/feature-catalog.md`. The token migration in `docs/architecture/deploys.md`. `docs/creators/official-accounts.md` updated for the new providers. |

**New patterns needing a justification:**

1. Object storage with presigned direct uploads (B2 through boto3).
2. Media processing with ffmpeg on its own queue.
3. An AI moderation client: the first OpenAI and Anthropic calls in the backend.
4. CDN delivery through a Cloudflare Worker (infrastructure outside the repo's deploy).
5. Encrypted third-party tokens at rest.
6. Outbound social publishing clients.
7. A client-side PUT from the browser to B2: an exception to "htmx owns server state". It doesn't talk to our server,
   but it is still a second way to do something a row covers.
8. Work that runs at a time a person chooses: the minute sweep over due scheduled posts.

### Architecture

Run on this plan with the `architecture-review` skill, in a fresh agent given only this doc:

```text
Architecture review (architecture-review skill) on plan docs/media/member-uploads-design.md (17 Dec 2026):
- Patterns: reuses AppTask and queue routing (new media queue), Beat schedule, Cron monitors, Discord outbox,
  notify_user, Soft delete, One file per endpoint, Typed responses, Pilot features (affiliation, tribe_chief,
  auth_group scopes exist), Feature gates, Rust components, htmx owns server state, Expand-then-contract
  migrations, Tests never reach the network. Tracking reuses the creators sync and announce.py.
  New, each needing a person's justification and handle (none recorded, so not ready to build):
  1 B2 object storage + presigned upload, 2 ffmpeg processing queue, 3 AI moderation client (OpenAI, Anthropic),
  4 Cloudflare Worker delivery, 5 encrypted tokens at rest, 6 social publishing clients,
  7 browser PUT to B2, 8 person-scheduled work (minute sweep).
- Scale: busy = ~100 files/day, ~20 videos/day of up to 2 min; 2-5 min per video on a 1-2 slot media worker,
  ~1-2 slot-hours/day: fits. Memory ~1-2 GB with ffmpeg threads and resolution capped, under the 3 GB limit.
  Upload rows: thousands a year. CreatorAccount backfill row count needs production data.
- Limits: no ESI. Discord: one review alert on empty->non-empty plus a daily reminder; member DMs ~100/day,
  far under ~1 DM/s. Instagram 150 posts/month vs 50 per 24 h; TikTok ~15/day; YouTube 100 uploads/day [verify].
- Docs: feature doc, external-limits.md, patterns.md rows, celery-queues.md, dev.sh, README, feature-catalog.md,
  deploys.md (token migration), official-accounts.md, docs/README.md.
- Fixed (folded into this plan after the review): two missing new patterns (7, 8); scheduled posts by minute
  sweep, not eta; publishing off the transcode queue; ffmpeg image, thread caps and production timeouts
  (time_limit() is a test helper); chained idempotent pipeline tasks; Worker cost by requests not views;
  B2 egress allowance for worker downloads; full expand-then-contract for encrypting every CreatorAccount
  token; additive multi-channel routing with per-(item, channel) dedupe; TikTok refresh on use under a lock;
  race-safe quota; missing docs.
- Open: justifications for patterns 1-8 (a person, with handle); OpenAI and Anthropic RPM/TPM for the
  account tiers vs the busiest hour of frame calls, and 429 behaviour; production host CPU/RAM headroom for
  the media worker; CreatorAccount row count for the backfill; B2 "standard usage" terms for free calls.
```

## 12 Build phases

| Phase | What | Gate to start |
| --- | --- | --- |
| 0 | Decisions on the open questions. Accounts: Cloudflare zone, B2 bucket and keys, PhotoDNA application, Meta app, Google Cloud project, TikTok developer app (the audit takes longest, so start it now). Issues opened with designs or sign-offs. | This doc reviewed |
| 1 | **Tracking:** Instagram and TikTok providers in the creators sync, multi-channel Discord routing, encrypted tokens. | Pattern 5 (encrypted tokens) justified |
| 2 | **Uploads in shadow mode** for a hand-picked group: upload, pipeline, review queue, gallery, takedown. Every file goes to a person. | PhotoDNA approved or the risk accepted in writing; designs signed off |
| 3 | **Auto-decisions on:** auto-reject, then auto-publish for images; video later. | The agreement measurement in section 05 |
| 4 | **Publishing:** YouTube first (no audit), then Instagram, then TikTok once its audit passes. | Licence text agreed (open question 6) |
| 5 | **Widen** to every active member. | Review load and cost measured in Phase 3 |

## 13 Risks

| # | Risk | Mitigation |
| --- | --- | --- |
| R1 | Illegal content (CSAM) is uploaded before a hash service is approved | Trusted members only; every file reviewed in shadow mode; PhotoDNA before widening; quarantine path; a named operator for NCMEC reports |
| R2 | OPSEC leaks: fleet comps, intel channels or structure timers in a screenshot, posted publicly | An `opsec` flag always goes to review; reviewers check against a short Pulse OPSEC list; social posts are approved one by one |
| R3 | Real-life personal data (faces, names, Discord handles) or EXIF GPS published | EXIF stripped by re-encoding; Claude flags personal information for review |
| R4 | The AI is wrong: false passes on video (frame sampling misses short shots) or drifting scores after model upgrades | Shadow mode; no auto-publish for video at first; model version stored per run; thresholds re-tuned from stored scores |
| R5 | Copyrighted music causes Content ID claims, muting or strikes on the alliance channels | Music flag goes to review; TikTok's music consent; a guideline that clips use game audio only |
| R6 | Platform tokens lapse (Instagram 60 days, TikTok refresh rotation, Google "Testing" mode 7 days) and publishing or tracking stops silently | Refresh tasks with Sentry cron monitors; alerts a week before; the consent screen in production |
| R7 | Leaked publishing tokens let someone post as the alliance | Encrypted at rest; superuser-only linking; minimum scopes; rotation runbook |
| R8 | Vendor terms change: TikTok audit refused, Meta access tiers, YouTube quota | Each platform behind its own adapter; drafts or a scheduler (Buffer, Ayrshare) as a fallback |
| R9 | Production host load from ffmpeg | Its own queue at concurrency 1–2 with a memory cap; videos are capped at 2 minutes |
| R10 | Online safety law (UK Online Safety Act, EU Digital Services Act) may treat a public gallery of user uploads as a user-to-user or hosting service with duties: risk assessment, notice and action | Ask someone qualified (open question 12). Keeping the gallery behind login shrinks it. |
| R11 | Review backlog at busy volume (about 30 a day) | Auto-decisions in Phase 3; per-member pending cap; 14-day expiry; a weekly queue report |
| R12 | Members withdraw consent after a social post | The takedown list and the manual deletion runbook; consent text says platform deletion is best effort |

## 14 Open questions for the team

1. **Cloudflare and DNS.** Is minmatar.org's DNS on Cloudflare? TLS ends at the host's nginx today. Workers custom
   domains and the CSAM tool need the zone on Cloudflare, either by moving DNS (records can stay DNS-only) or by
   putting a separate media domain on Cloudflare.
2. **Who is the "provider"?** Who is the named operator for NCMEC reports and law-enforcement requests? The alliance
   isn't a legal entity.
3. **Reviewers.** Is it Pulse chiefs only, or also Thinkspeak (who already moderate creators and Reddit)? Who
   publishes to social accounts?
4. **Who counts as "trusted" before Phase 5?** A named group, or a rule such as active for 90 days?
5. **Where approved media shows on the site.** A public gallery, members only, or only /alliance/content and the social
   accounts? Public raises R10.
6. **Licence text** for the upload form: what members grant, the credit options, and how withdrawal works. It needs
   wording people trust.
7. **CCP's content policy** for using EVE material in alliance social posts was not checked.
8. **OPSEC policy.** What may never appear (intel channel names, staging systems, doctrine fits)? The rubric and
   reviewers need a short list.
9. **File types.** GIF and HEIC? Animated WebP?
10. **Keep originals** after re-encoding? Better quality for later social edits, at about 30–50% more storage.
11. **Longer YouTube videos.** A Pulse-only path with a higher cap, or keep YouTube to Shorts and short clips?
12. **Online safety law.** Do UK OSA or EU DSA duties apply to a public gallery? Advice needed before Phase 5.
13. **Third-party scheduler** for publishing (Buffer about $15 a month) instead of building the three adapters, at
    least for TikTok until the audit passes?
14. **Retention.** How long do rejected files stay (proposal: 30 days, then a lifecycle rule deletes them) and how
    long do moderation rows stay?

## 15 Vendor facts to re-check before building

- YouTube's 2025–2026 changes: an uploads bucket of 100 a day at 1 unit each; uploads from unaudited projects no longer
  forced private (2 Nov 2026).
- Instagram: 50 or 100 API posts a day; carousel up to 10 or 20 items; whether Instagram Login needs a linked Facebook
  Page; whether the API can delete media.
- TikTok: token lifetimes (2 hours and 180 days); whether unaudited Upload (drafts) mode works for a public account;
  whether `PULL_FROM_URL` accepts signed query strings; the review needed for `video.list`; whether there is a delete
  endpoint.
- B2: whether a signed `Content-Length` on presigned PUT is enforced; whether Backblaze's Worker guide (marked stale)
  still uses SigV4.
- Cloudflare: whether the CSAM tool covers video, and that it is available on the Free plan.
- PhotoDNA's free monthly cap.
