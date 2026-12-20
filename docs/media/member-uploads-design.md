# Member video and screenshot submissions for the alliance's socials: design

**Status:** built in #3607. This is the design as agreed; [README.md](README.md) is how it works now, and says where the
build differs. Drafted 17 Dec 2026; vendor facts and prices were checked on 17 Dec 2026, sources in section 12.

**The MVP.** Trusted Thinkspeak members submit finished **videos** and **screenshots** on my.minmatar.org. Each
submission is checked against quality specs, reviewed by an agent through the site's MCP, and approved by a superuser.

- **Videos go to YouTube**, uploaded as **private** first. A superuser watches the processed video on YouTube and then
  makes it public.
- **Screenshots go to Instagram**, as a single image or a carousel of up to 10. Instagram has no private or draft
  posts, so the superuser approves the exact JPEGs and caption that will be posted.

Either way, the file is deleted once the platform confirms the post. Instagram Reels and TikTok come after the MVP
(section 10), on the same pipeline.

Each point is tagged with where it comes from:

- **[agreed]**: the team's answer to a question in an earlier draft.
- **[proposal]**: a design call for review.
- **[verify]**: a vendor fact to re-check before building.

## For reviewers

**Already decided (17 Dec 2026):** Q1, Q2 and Q4 to Q8 were accepted as proposed, and Q10 is a sign-off without
wireframes. Superusers can still change any of them in review.

**What we're asking.** Read the part for your role, then answer the questions below in the pull request: approve, or
say what to change. Anything marked **[agreed]** is already settled by the team, so it needs no answer unless it reads
wrong. Nothing gets built until the questions marked "before building" are answered.

**What to read** (about 15 minutes for everyone except engineers):

**What people do, end to end:** section 15 lists every account, setting, decision and click a person has to make,
in order.

| You are | Read | Skip |
| --- | --- | --- |
| A superuser (you approve and publish) | 01, 02, 03, 06, 07, 09, 11, 15 | 04, 12, 13 |
| A Thinkspeak chief or submitter | 01, 02, 03 (what passes the check, and what you fill in), 09 (the terms you tick) | 04 to 08, 11 to 17 |
| An engineer or architecture reviewer | Everything, especially 04, 05, 13, 15 and 16 | — |

### Questions for people

| # | Question | Who answers | Proposed answer | When | See |
| --- | --- | --- | --- | --- | --- |
| Q1 | Start with videos to YouTube and screenshots to Instagram, and add Instagram Reels and TikTok after? | Superusers | **Agreed 17 Dec 2026**: Yes | Before building | 01, 10 |
| Q2 | Are the spec-check values right? Videos: at least 1080p, 24 to 60 fps, half YouTube's bitrate, stereo, Shorts 3 minutes or less, 5 GB. Screenshots: PNG or JPEG, at least 1920 px on the long side, shape between 4:5 and 1.91:1, 1 to 10 per post. 5 submissions a day. | Thinkspeak chiefs and submitters | **Agreed 17 Dec 2026**: As in the tables | Before building | 03 |
| Q3 | Who gets the Media submitter rank to start, and how many? | Thinkspeak chiefs | A handful, chosen by the chiefs | Before launch | 04 |
| Q4 | Approve the submission terms as written | Superusers | **Agreed 17 Dec 2026**: As written | Before building | 09 |
| Q5 | Approve the YouTube description and Instagram caption templates and their hashtags | Superusers | **Agreed 17 Dec 2026**: Based on the Providence video | Before launch | 06 |
| Q6 | Deny submissions automatically after 30 days of waiting? | Superusers | **Agreed 17 Dec 2026**: Yes | Before building | 06 |
| Q7 | Keep YouTube ads off for videos with outside music until a few go out without claims? | Superusers | **Agreed 17 Dec 2026**: Yes | Before launch | 09 |
| Q8 | How many superusers will get the DMs, and is a daily reminder the right rate? | Superusers | **Agreed 17 Dec 2026**: Every superuser; batched, then daily | Before building | 06 |
| Q9 | Why can't the existing patterns do the job? Five new patterns need a person's reason, in their own words, with their GitHub handle (an agent can't write it) | A maintainer | — | Before building | 13 |
| Q10 | Wireframes for the four screens (Submit, My submissions, Approval, Publishing setup), or a person's sign-off to build without them | A superuser | **Decided 17 Dec 2026: sign-off, no wireframes.** The person's GitHub handle and reason still go under "Signed off by" in the issue; an agent can't write them | Before building | 13 |
| Q11 | The production server's upload speed, monthly bandwidth cap and free disk space | The maintainer who runs production | — | Before building | 04, 11 |
| Q12 | Which MCP the review tools join, once it's released | Whoever owns that MCP | The 17 Dec 2026 release | Before pull request 2 | 05 |
| Q13 | Who verifies the channel for long videos, and who are the two people who can sign in to it? | Superusers | — | Before launch | 06 |
| Q14 | Who owns the Instagram login, switches the account to a professional (Creator or Business) account and creates the Meta app? | Superusers | — | Before pull request 4 | 06 |

**What changes if you say no.** Q1: starting with TikTok adds TikTok's audit before the first post; starting with
Reels adds a resumable video upload to Instagram. Q6: without the 30-day limit, the daily reminder keeps going until someone decides. Q10: without
wireframes or a sign-off, the issue can't be opened.

## 01 Decisions

| Topic | Decision |
| --- | --- |
| MVP scope | **[agreed]** Videos and screenshots for the alliance's socials, the easiest path first. **[agreed]** Videos to YouTube (landscape videos and vertical Shorts): no app audit and no transcoding. The channel is already linked to the site, and its uploads are already announced in Discord. Screenshots to Instagram (single image or carousel): no App Review for our own account **[verify]**, and only a resize to JPEG. |
| Who can submit | **[agreed]** A set number of people in Thinkspeak. **[proposal]** A "Media submitter" rank in the Thinkspeak group (`pulse.thinkspeak`); its chiefs give the rank. |
| Moderation | **[agreed]** No automatic moderation pipeline, because submitters are trusted. OPSEC is the submitter's job. |
| Quality | **[agreed]** Enough guardrails to keep it high quality. **[proposal]** Five gates, in section 03: trusted submitters, an automatic spec check, an agent review, superuser approval, and a last look at exactly what goes out (the private video on YouTube, or the final JPEGs for Instagram). |
| Review | **[agreed]** On the website, built for agents. **[agreed]** The review tools are added to the site MCP that is releasing on 17 Dec 2026. |
| Final approval | **[agreed]** A superuser approves or denies, on the site. Superusers are DMed until they decide. Denying deletes the file at once. Approving publishes now, with no scheduling. |
| Where approved media shows | **[agreed]** Nowhere on the website itself; it is for the socials. The published YouTube video shows wherever official YouTube videos already show (section 08). Instagram posts are announced in Discord. |
| Ownership | **[agreed]** The author is credited, and Minmatar Fleet owns the submission. Use of EVE footage falls under CCP's Content Creation Terms (section 09). |
| File preparation | **[agreed]** Submitters optimise their own files; final versions only, and they keep the originals. YouTube gets the original video unchanged. **[proposal]** For Instagram, the site only resizes screenshots to 1440 px wide and saves them as sRGB JPEG, because Instagram takes nothing else. It never crops; a submitter who wants a 4:5 crop for the feed uploads one. |
| Retention | **[agreed]** Nothing is kept after publishing. |
| Third-party schedulers and Cloudflare | **[agreed]** Neither. The site calls the platforms' APIs itself; DNS stays at Namecheap. |
| Cost | About $0.40 a month for the MVP (section 11). Screenshots add almost nothing. |

## 02 The MVP flow

```text
 submitter        site (Django + Celery)                        agent (site MCP)       superuser
 ─────────        ──────────────────────                        ────────────────       ─────────
 upload ────────► presigned PUT ──► B2 incoming/<uuid>
 "done" ────────► spec check (ffprobe over a signed URL),
                  thumbnail and frame sheet ──► waiting
                  DM superusers (batched, then daily) ───────────────────────────────► "1 video waiting"
                                               list_pending, get_submission,
                                               get_media (frame sheet) ◄──
                                               add_review: checklist, title,
                                               description draft ──►
                  approval page with the agent's review ─────────────────────────────► approve or deny
                    deny    ──► file deleted, submitter told why
                    approve ──► YouTube resumable upload of the original, PRIVATE
                                (session saved, so a restart resumes, never re-uploads)
                                YouTube processed ──► superuser watches it on YouTube,
                                                      checks quality and copyright claims
                                  ├─ Make public ──► public; B2 file deleted
                                  └─ Discard     ──► YouTube video deleted; B2 file deleted
 hourly ────────► creators sync picks up the public video ──► Discord announcement (outbox),
                  submitter DMed with the link
```

Screenshots follow the same path up to the approval page, with three differences:

```text
 "done" ────────► spec check (Pillow), then render: 1440 px wide, sRGB JPEG, under 8 MB ──► waiting
                  approval page shows the exact JPEGs and caption that will be posted
                    approve ──► Instagram fetches each JPEG from a 1-hour signed B2 link,
                                one container per image (+ a carousel container), then publish
                                (container IDs saved, so a restart publishes once, never twice)
                                published ──► B2 files deleted; Discord announcement (outbox);
                                              submitter DMed with the link
```

## 03 Quality guardrails

| # | Gate | What it catches |
| --- | --- | --- |
| 1 | **Trusted submitters.** Only holders of the Media submitter rank can submit, and Thinkspeak's chiefs choose them. | Volume and off-brand work |
| 2 | **Automatic spec check** on arrival (tables below). A file that fails is deleted, with the exact reason. | Low resolution, low bitrate, wrong format, too short, no audio, a shape Instagram won't take |
| 3 | **Agent review** with a fixed checklist (section 05) | Things a person should look at: black or frozen stretches, other channels' watermarks, CCP logos used as branding, a real-life name or private channel in view, a blurry or badly compressed screenshot, a weak title or caption |
| 4 | **Superuser approval** on the site, with the agent's review and drafted title and description | Anything off-brand. The superuser also fixes the copy |
| 5 | **A last look at what goes out.** Videos: uploaded to YouTube as private; a superuser watches YouTube's processed version and its copyright check in YouTube Studio, then presses Make public. Screenshots: Instagram has no private posts, so the approval page shows the exact JPEGs and caption, and Approve posts them. | Bad encodes, audio problems, Content ID claims, a bad resize, all before anyone sees it |

### The spec check: videos

These are **[agreed]** values, held in Django settings, so changing one needs a restart but no code change.

| Check | Landscape video | Vertical (Short) |
| --- | --- | --- |
| Container and codec | MP4 or MOV; H.264 or HEVC video; AAC audio | Same |
| Resolution | At least 1920×1080, 16:9 | At least 1080×1920, 9:16 |
| Frame rate | 24 to 60 fps | Same |
| Video bitrate | At least half of YouTube's recommended upload rate: 4 Mbps at 1080p30, 6 at 1080p60, 18 at 4K30, 27 at 4K60 | Same, for its resolution |
| Audio | Present, stereo, 44.1 or 48 kHz | Same |
| Length | 10 seconds or more. Over 15 minutes needs the channel verified **[verify]** | 10 seconds to 3 minutes (YouTube's Short limit) |
| Size | Up to 5 GB, the most one presigned PUT can carry. Larger files come after the MVP, with multipart uploads (section 10). | Same |

### The spec check: screenshots

| Check | Value |
| --- | --- |
| Format | PNG or JPEG |
| Size | At least 1920 px on the long side (1080p screenshots and up); up to 30 MB a file |
| Shape | Between 4:5 (tall) and 1.91:1 (wide), Instagram's range. A 16:9 screenshot fits as it is. Ultrawide (21:9) doesn't: the submitter crops it. |
| How many | 1 to 10 in one submission. One is a single post; 2 to 10 make a carousel, in the order given. Instagram allows 20 **[verify]**; 10 keeps carousels short. |

What the site does to screenshots, and nothing more: resizes them to 1440 px wide (Instagram's maximum), converts
them to sRGB, saves them as JPEG under 8 MB, and drops the file's metadata. The submitter sees the result before they
send it.

### For both

- **Submissions per submitter:** 5 in a rolling 24 hours, videos and screenshot sets together. The count takes a `select_for_update` lock on the
  submitter's quota row, so two uploads at once can't both get through.
- **The file stays the one that was checked:** the check records the object's ETag (`Submission.checked_etag`, read before and after the frames are taken) and every YouTube, Reels and TikTok publish refuses a file whose ETag changed. The upload link lasts 30 minutes. ffprobe and ffmpeg read the file as MP4/MOV only, over http(s) only (`probe.INPUT_OPTIONS`). An agent's media link is fetched on the address that was checked (`app.safe_fetch`).
- **Upload size:** the presigned PUT signs the declared `Content-Length`. B2 has no POST policy, so this is what holds
  the size limit.
- **How the check runs:** ffprobe reads the file through a short-lived signed URL, so nothing is downloaded. It runs
  under a subprocess `timeout=` and Celery's `soft_time_limit`.
- **A fit line for the submitter:** "Fits: YouTube video, 4K60, 12:40.", "Fits: Instagram carousel, 6 images." or
  "Doesn't fit: 1280×720 is below 1080p."

### What the submitter gives

- **The video file**, or **1 to 10 screenshots** in order.
- For a video: a **title** (up to 100 characters, YouTube's limit), a **one-sentence summary**, and **chapters**
  (optional) for long videos.
- For screenshots: a **one-sentence caption**, and optional **alt text** for each image (Instagram supports it).
- **Credit**: the character name, filled in for them, plus an optional link to the original if it was posted
  elsewhere first.
- **Music** (videos): none, EVE's own audio, or outside music with its source and licence. Outside music without a
  licence can't be submitted.
- **AI-generated or altered?** This sets YouTube's `containsSyntheticMedia`, and is said in the Instagram caption.
- **The submission terms** (section 09), ticked on each submission.

## 04 Architecture

*For engineers. Others can skip to section 05.*

### Components

| Component | Notes |
| --- | --- |
| New Django app | Submission, agent review, YouTube post and Instagram post models; endpoints one file each; its own Celery queue. |
| B2 client | The S3-compatible API through boto3, which becomes a backend dependency. One application key, limited to this bucket. The browser uploads with a presigned PUT, because B2 doesn't support browser POST uploads **[verify]**. Instagram fetches each JPEG from a presigned GET link that lasts an hour, because its API takes images only by a public URL; the bucket stays private. The bucket's CORS allows PUT from my.minmatar.org only. Lifecycle rules abort abandoned uploads after a day and keep only the latest version of a file. |
| Browser uploader | The one piece of client-side JavaScript: one PUT per file straight to B2, with a progress bar. It can't go through our server, because nginx caps request bodies at 10 MB (`proxy/reverse_proxy.conf`). Everything else on the pages is htmx and Rust components. |
| Media worker | One new Celery service at concurrency 2, with replicas taken from an existing service, for the media queue. It runs ffprobe and makes the thumbnail and frame sheet (ffmpeg seeking over the signed URL: seconds per video). It checks and resizes screenshots with Pillow (already a backend dependency), under a pixel limit so a huge or malformed image can't exhaust memory. It also runs the YouTube uploads and Instagram posts (I/O). Rendering is light in the MVP, so one service is enough. It stays off `community`, so a multi-GB upload never holds up the creators sync, Discord or groups work. ffmpeg is installed only in this service's image or build target. The service sets its own `mem_limit`. |
| YouTube upload | Resumable upload of the original, streamed with ranged B2 GETs of 64 MB or less, so a file is never held in memory. The session URI and bytes sent are saved on the post. A beat reconciler resumes posts stuck in "uploading" after a deploy or a killed worker, and no task runs past an hour. A retry always continues the saved session; it never starts a second upload for the same post. `exclusive=` per post. |
| Instagram post | The Instagram API with Instagram Login (`graph.instagram.com`, scopes `instagram_business_basic` and `instagram_business_content_publish`; no Facebook Page needed **[verify]**). One container per image, a carousel container for 2 to 10, then `media_publish`. Container IDs are saved on the post before publishing, and the publish step checks the container's status first, so a retry never posts twice. Containers expire after 24 hours, so a post not published by then starts again from new containers. |
| MCP review tools | Added to the site MCP releasing on 17 Dec 2026 (section 05). |

### Data model (sketch)

- **Submission** (kind: video or screenshots):
  - submitter, title or caption, summary, chapters, credit and link;
  - music declaration, AI flag and terms version;
  - for a video: object key, plus the file's size, width, height, duration, frame rate, codecs and bitrates;
    thumbnail and frame-sheet keys;
  - spec-check result;
  - status: uploading, checking, failed check, waiting, denied, publishing, private on YouTube, public, discarded,
    deleted;
  - decision fields (who, when, note).

  The row is kept after the file is deleted, so the site still knows who made which post.
- **SubmissionImage**: the submission, its position, the original and rendered JPEG keys, width, height, size and alt
  text.
- **AgentReview**: the reviewer (agent key or person), the checklist results, the recommendation, and the drafted
  title, description and tags.
- **YouTubePost**: the submission; title, description, tags, `selfDeclaredMadeForKids` (false),
  `containsSyntheticMedia`, and Short or video; the approving superuser; the upload session URI and bytes sent; the
  YouTube video ID; processing status; the made-public time and who made it public.
- **InstagramPost**: the submission; the caption; the container IDs; the Instagram media ID and permalink; the
  approving superuser; the published time.
- **Publishing credential** **[proposal]**: a new, additive model holding the official YouTube channel's
  `youtube.upload` refresh token and the Instagram account's long-lived token, each **encrypted** (Fernet through `MultiFernet`, so the key can rotate; `cryptography`
  becomes a backend dependency).
  - The existing read-only `CreatorAccount` link (`backend/creators/official.py`) stays as it is. Encrypting every
    creator token is a separate, later job.
  - It uses the creators app's existing Google OAuth client, because a new client can't refresh tokens issued to the
    old one.
  - The key is in the environment of app, beat and the media worker, and kept with the backup keys.
  - Instagram's long-lived token lasts 60 days. A weekly beat task refreshes it, and superusers are DMed if the refresh
    fails.

### Access (pilot features)

Every check goes through `require_feature` (`backend/groups/helpers/feature_access.py`). Nothing checks `is_superuser`
directly.

| Feature | Scope | Who |
| --- | --- | --- |
| Submit videos and screenshots | `auth_group`, wired to the Media submitter rank's group | The chosen Thinkspeak members |
| Approve and publish | `staff`, with a new staff permission | Superusers. `has_perm` is always true for them, and nobody else gets the permission. |

Each feature needs a row in `docs/auth/feature-catalog.md` and a gate in `frontend/app/src/json/feature_gates.json`.

## 05 Agent review (through the site MCP)

**[agreed]** The tools are added to the MCP that is releasing on 17 Dec 2026. It wasn't in the repository or an open
pull request when this was written, so the wiring is confirmed when it lands. Whatever its shape, the media toolset
keeps the guardrails the existing agent endpoints in `backend/agent_access/` have:

- a per-key flag, off by default (as `can_use_esi` is for ESI);
- a kill switch and a writes switch in a settings row;
- every call recorded in a call table;
- tools that read, and one tool that writes but changes nothing public.

| Tool | What it does | Kind |
| --- | --- | --- |
| `list_pending` | Submissions waiting for a decision, oldest first | Read |
| `get_submission` | Metadata, the spec-check result, the submitter's declarations, and earlier reviews | Read |
| `get_media` | For a video, the thumbnail and the frame sheet (a grid of frames, one every few seconds, that an agent can see), plus a 10-minute signed link to the file. For screenshots, the rendered JPEGs exactly as Instagram would get them. | Read |
| `add_review` | Records the checklist results, a recommendation (approve, deny, needs changes) and a drafted title, description and tags, or caption | Write. It changes nothing public. |

**No approve or publish tool.** Approving publishes, which can't be undone (tier 4 in
`docs/operations/reversibility.md`), and an agent key doesn't prove who is acting: almost every key is created by a
superuser, scheduled ones included. So a superuser presses Approve and Make public on the site.

**The review skill.** A new skill under `.claude/skills/` holds the checklist, so every agent reviews the same way:

1. **Spec check passed**, and the fit matches the title (a Short is vertical, a video is landscape).
2. **Frames or images:** sharp and well exposed after the resize, no long black or frozen stretches, no other channel's watermark, no CCP or EVE logo used as our
   branding, and nothing that reads as official CCP content.
3. **Personal details:** no real-life name or face, and no private channel, chat window, local list or fleet window
   that names people. The
   submitter owns OPSEC; this is only a second look.
4. **Music** declared, and licensed if it's outside music (videos).
5. **Copy:** a title and description, or a caption, in the house style (section 06), ending with the credit and the
   notice from section 09.

**Running it.** A superuser asks their agent to "review the pending submissions", or a scheduled Claude task runs the skill
every few hours on a review-only key. The superusers' DM reminder shows the latest recommendation.

## 06 Approval and publishing

### The approval page (superusers)

- Waiting submissions are listed oldest first. Each one shows:
  - for a video, the thumbnail, the frame sheet, and the file through a 10-minute signed link;
  - for screenshots, the rendered JPEGs in carousel order, at full size;
  - the spec check and the submitter's declarations;
  - the newest agent review, with its title, description and tags, or caption, filled into the form.
- **Approve** on a video uploads the original to YouTube as **private**, with the form's title, description and tags, and
  `selfDeclaredMadeForKids` and `containsSyntheticMedia` set explicitly.
- **Approve** on screenshots posts them to Instagram at once, with the form's caption. The button says so ("Post to
  Instagram now. Instagram posts can't be made private, and the site can't delete them."), because removing one means
  deleting it in the Instagram app **[verify]**.
- **Deny** asks for a short note. The file is deleted at once and the submitter gets the note by DM.
- When YouTube has processed the video, the page shows its link. A superuser watches it on YouTube (quality, and the
  copyright check in YouTube Studio), then presses:
  - **Make public**: `videos.update` to public. The B2 file is deleted once YouTube confirms.
  - **Discard**: the YouTube video and the B2 file are both deleted, and the submitter is told why.
- **DMs until decided** **[agreed]**:
  - Each superuser gets a DM through `notify_user` (`backend/notifications/service.py`) when a submission arrives, with
    arrivals within 15 minutes batched into one.
  - A reminder goes once a day while anything waits, or sits private on YouTube, with the count, the oldest, and the
    agent's recommendation.
- **Waiting too long** **[agreed]**: after 30 days a submission is denied automatically, with a DM to the submitter
  and the superusers a week before.

### The house style for YouTube

**[agreed]** Follow the alliance's video "Second Providence War - YC 129"
(<https://www.youtube.com/watch?v=Ac0J9tuAY-g>, published 29 Nov 2026). Its description is a one-sentence summary, a
credit line with a link, and three hashtags:

```text
Minmatar Fleet Alliance announces their second war into Providence, a holy war against Curatores Veritatis Alliance.

Originally created by Dereekb- https://www.youtube.com/watch?v=CFlMkOk4rcg&feature=youtu.be

#EVEOnline #Minmatar #FactionWarfare
```

The form starts from:

```text
<one-sentence summary>

Created by <character> for Minmatar Fleet<, original: link>

<chapters, if given>
Join us: https://my.minmatar.org

#EVEOnline #Minmatar #FactionWarfare

<the notice from section 09>
```

**The Instagram caption** starts from:

```text
<one-sentence caption>

Shot by <character> for Minmatar Fleet<, AI-altered if declared>
Join us: link in bio

#EVEOnline #Minmatar #FactionWarfare #EVEscreenshots

<the notice from section 09>
```

Instagram captions take up to 2,200 characters and 30 hashtags; links in captions don't work, so it points to the bio.
The templates and the hashtags are settings.

### The YouTube account

- **Channel:** [@MinmatarFleet](https://www.youtube.com/@MinmatarFleet).
- **Google Cloud:** the project behind the creators app's OAuth client, with the YouTube Data API and a consent screen
  set to **In production**. In "Testing", refresh tokens die after 7 days.
- **Linking:** an owner or manager of the channel links it once in the Django admin with `youtube.upload`. The existing
  link is read-only (`backend/creators/oauth.py`).
- **Long videos:** verify the channel (phone verification) so it can upload videos over 15 minutes **[verify]**.
- **Quota:** since June 2026, uploads have their own bucket of 100 a day **[verify]**. The MVP makes a few a week.
- **Unaudited projects:** since 2 Nov 2026, their uploads are no longer forced private **[verify]**. The MVP uploads
  private on purpose anyway.
- **Sign-in:** at least two people should be able to sign in to the channel, recorded in private operations notes.

### The Instagram account

- **Account:** [@minmatarfleet](https://www.instagram.com/minmatarfleet/), switched to a professional account (Creator
  or Business) in the Instagram app. It's free and keeps the followers.
- **Meta app:** a Meta developer app with the Instagram API with Instagram Login. The account is added to the app's
  roles, so Standard Access is enough for posting to our own account and no App Review is needed **[verify]**.
- **Linking:** an owner of the Instagram login links it once in the Django admin, through the app's sign-in.
- **Limits:** 50 or 100 posts a day (Meta's page gives both **[verify]**; a carousel counts as one), and 400 containers
  a day. The MVP makes a few a week.
- **Sign-in:** at least two people, with two-factor sign-in, recorded in private operations notes.

### The publishing setup page (superusers)

**[agreed]** One page walks a superuser through linking everything, in order, and shows what is still missing. It
replaces scattered Django-admin steps, and the setup doc (a new publishing-setup page under docs/media, written with it) has the
same steps with screenshots.

| Step | What the page shows | What the person does there |
| --- | --- | --- |
| 1. Storage (B2) | Whether the bucket key is in production's environment, and a **Test** button that writes, reads and deletes a small file, and checks CORS | Follows the steps to make the bucket, key, CORS and lifecycle rules (the exact JSON is on the page to copy); the maintainer sets the key |
| 2. Encryption key | Whether the key is set in app, beat and the media worker | The maintainer runs the command shown and sets it in all three |
| 3. Media worker | Whether the worker answered in the last few minutes, and that ffmpeg is present | — |
| 4. YouTube | Whether the Google project is ready (API on, upload scope, consent screen in production), the linked channel, and when the token last worked | Presses **Connect YouTube** and signs in as the channel's owner; **Test** reads the channel |
| 5. Instagram | Whether the Meta app's ID and secret are set, the linked account, and the token's expiry date | Presses **Connect Instagram** and signs in as the account's owner; **Test** reads the account |
| 6. Discord | The channels that announce YouTube videos and Instagram posts | Picks each channel |
| 7. Submitters | The Media submitter rank and who holds it | Links to the Thinkspeak group page, where chiefs give the rank |
| 8. Agent reviews | The agent keys with the media flag, and the last review | Links to making a review key |
| 9. Ready | A green check per step; submissions open only when steps 1 to 5 pass | — |

Secrets are never typed into the page or shown on it. Keys live in production's environment, as every other key does
today; the page only says whether each one is set and whether it works. OAuth sign-ins (YouTube, Instagram) happen on
Google's and Meta's own pages, and the tokens are stored encrypted. The page is behind the same staff permission as
approval. Each pull request adds its own steps to the page.

## 07 Retention

**[agreed]** Nothing is kept after publishing, and denied files are deleted at once.

| File | Deleted when |
| --- | --- |
| Failed the spec check, or denied | At once |
| Made public on YouTube | Once YouTube confirms, with the thumbnail and frame sheet |
| Posted to Instagram | Once Instagram returns the published media ID: originals and rendered JPEGs |
| Discarded after the private check | At once, on YouTube and in B2 |
| Waiting 30 days | Denied automatically, then deleted |
| Abandoned uploads | After a day, by B2 lifecycle rule |
| Anything left by mistake | A daily task deletes objects older than 30 days that have no live submission |

B2 keeps old versions by default, and a delete without a version ID only hides the file. So the lifecycle rule keeps
only the latest version (hidden files deleted after a day). Deletes run in tasks, never in web requests.

## 08 Tracking and Discord

**For the MVP, this already exists.** The official YouTube channel is on the `minmatar-fleet` service user
(`docs/creators/official-accounts.md`):

- `sync_creator_media` picks up its videos every hour;
- `backend/creators/announce.py` posts each new one once to the account's Discord channel through the outbox;
- `import_creator_posts` puts them on /alliance/content, as it does for every official YouTube video today.

The MVP adds two things:

1. When a video is made public, the site creates the creator item at once, so the Discord announcement isn't an hour
   late.
2. It links the item to the submission, so the submitter gets a DM with the link.

**Instagram is new to tracking.** The creators app follows only Twitch and YouTube today. For the MVP, the site
knows each Instagram post because it made it: on publishing, it records the post and sends the Discord announcement
through the outbox, to the channel set for the official Instagram account, and DMs the submitter. Picking up posts
made in the Instagram app is later (section 10).

Two notes for the official account:

- Creator moderation can suspend it (`creators.moderate`). A suspended official account must block only the creator
  feed, never publishing.
- Syncing Instagram posts made elsewhere, TikTok tracking, and announcing to several Discord channels come later
  (section 10).

## 09 Ownership and CCP's rules

**[agreed]** The author is credited, and Minmatar Fleet owns the submission. Use of EVE footage falls under CCP's
Content Creation Terms, and no separate permission is sought.

- **Content Creation Terms**
  (<https://support.eveonline.com/hc/en-us/articles/8563917741084-EVE-Online-Content-Creation-Terms-of-Use>, current;
  linked from the 1 Oct 2026 giveaways policy):
  - Content "must be available free of charge to everyone and cannot be blocked behind a paywall or premium
    subscription."
  - Passive advertising is allowed: "pre-roll video ads, website ads, sponsor ad overlays".
  - Selling the content needs written permission.
  - Creators must check the terms for changes themselves.
- **The company's name [verify]:** Fenris's FAQ (<https://fenris.com/faq>) says CCP Games returned to independent
  ownership in May 2026 as Fenris Creations, and ccpgames.com/faq redirects there. The notice below uses the new name.
  A person should confirm it in a browser before launch, since the support site refused automated reads.
- **EULA:** CCP owns the game and its content. So what Minmatar Fleet owns is what the member made: the edit, the
  composition, the commentary and any original music. The footage is used under the terms above.

**The submission terms** **[agreed]**:

> You assign to Minmatar Fleet all your rights in this video or these screenshots (your edit, composition, framing,
> commentary and any original music), and we'll credit you as [character] when we post it. EVE Online footage and assets belong to Fenris Creations
> and are used under its Content Creation Terms. You confirm you made this, that its music is yours, EVE's, or licensed
> for this use, and that nothing in it breaks OPSEC.

**The notice on every post** **[agreed]**, as one setting:

> Fan-made content by [character] for Minmatar Fleet. Not affiliated with or endorsed by Fenris Creations. EVE Online®
> is a trademark of Fenris Creations.

**Other rules the checklist enforces:**

- Nothing official-looking, and no CCP logo as branding.
- Never behind Patreon or early access.
- YouTube monetisation stays off for videos with music until a few go out without copyright claims.

## 10 After the MVP

Each of these uses the same submissions, review and approval. Each is its own pull request.

| Next | What it adds | Before it starts |
| --- | --- | --- |
| Larger files | Multipart uploads with resumable parts, raising the cap from 5 GB to 10 GB | Pattern justified (section 13) |
| Instagram Reels | Uses the MVP's Instagram account, app and token. 4K vertical cuts are downscaled to 1080×1920 (Reels allow up to 1920 px), sent by resumable upload. | MVP shipped |
| Instagram sync | Instagram joins the creators sync, so posts made in the Instagram app are announced too | MVP shipped |
| TikTok | An app with the Content Posting API; **TikTok's audit is required before any public post**, and it requires a posting screen a person uses (privacy choice, toggles, music consent). FILE_UPLOAD, up to 4 GB. TikTok joins the creators sync. Limit: about 15 posts a day. | **Start the audit now**: it takes longest |
| Discord routing | Announcing to several channels per account (for example a corp channel when its pilot is credited), recorded per (item, channel) so nothing posts twice | — |
| Token encryption for all creator accounts | Expand-then-contract migration of `CreatorAccount` tokens (`docs/architecture/deploys.md`) | — |

## 11 Cost

| Line | MVP (about 40 videos a month, 1.5 GB each) | Busy (200 videos a month, 2 GB each) | Notes |
| --- | --- | --- | --- |
| B2 storage | $0 | $0.35 | $6.95/TB-month on the average held (a few days); first 10 GB free |
| B2 downloads | ≈ $0.40 | ≈ $3.70 | Each video is read once, to upload it to YouTube: 60 GB and 400 GB a month. The free allowance is 3× the average stored, so it is small because files are held briefly. Then $0.01/GB. |
| B2 API calls | $0 | $0 | Free **[verify the "standard usage" terms]** |
| YouTube Data API and Instagram API | $0 | $0 | Free |
| Screenshots (about 20 sets a month; busy 100) | ≈ $0 | ≈ $0 | A few MB each, held for days |
| Agent reviews | $0 on the site | $0 on the site | Agents run in the reviewers' Claude sessions |
| **Total** | **≈ $0.40** | **≈ $4** | |

**Not on the bill:**

- Upload bandwidth from the production host: 60–400 GB a month out to YouTube.
- Seconds of CPU per video for the spec check and frame sheet.
- Superuser time: two clicks and a watch per video.

## 12 Sources (all checked 17 Dec 2026)

*For anyone checking a fact.*

- **Backblaze B2:**
  - Pricing: <https://www.backblaze.com/cloud-storage/pricing>.
  - Transactions: <https://www.backblaze.com/cloud-storage/transaction-pricing>.
  - S3 API and presigned URLs (page dated 2025-12-10): <https://www.backblaze.com/docs/cloud-storage-s3-compatible-api>.
  - Lifecycle rules (page dated 2026-02-05): <https://www.backblaze.com/docs/cloud-storage-lifecycle-rules>.
- **YouTube:**
  - Revision history: <https://developers.google.com/youtube/v3/revision_history>.
  - Quota costs: <https://developers.google.com/youtube/v3/determine_quota_cost>.
  - Quota and compliance audits: <https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits>.
  - Videos: <https://developers.google.com/youtube/v3/docs/videos>.
  - What counts as a Short: <https://support.google.com/youtube/answer/15424877>.
  - OAuth production readiness: <https://support.google.com/cloud/answer/15549945>.
  - The house style: <https://www.youtube.com/watch?v=Ac0J9tuAY-g>.
- **Instagram:**
  - Content publishing: <https://developers.facebook.com/docs/instagram-platform/content-publishing/>.
  - Media (image specs, carousels, no deleting): <https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media>.
  - App Review: <https://developers.facebook.com/documentation/instagram-platform/app-review>.
- **TikTok (after the MVP):**
  - Direct Post: <https://developers.tiktok.com/doc/content-posting-api-reference-direct-post>.
  - Content sharing guidelines: <https://developers.tiktok.com/doc/content-sharing-guidelines>.
  - Media transfer: <https://developers.tiktok.com/doc/content-posting-api-media-transfer-guide>.
- **CCP / Fenris:**
  - Content Creation Terms:
    <https://support.eveonline.com/hc/en-us/articles/8563917741084-EVE-Online-Content-Creation-Terms-of-Use>.
  - Giveaways policy update: <https://www.eveonline.com/news/view/policy-update-giveaways>.
  - Fenris FAQ: <https://fenris.com/faq>.
- **The accounts:** <https://linktr.ee/minmatarfleet>.

## 13 Repository rules that apply before building

*For engineers and the maintainer. Q9 and Q10 come from this section.*

| Rule | What it needs for the MVP |
| --- | --- |
| A significant feature needs a design or a person's sign-off (`.claude/rules/issues.md`) | Four screens: Submit (with the fit line), My submissions, the approval page and the publishing setup page. **Decided: sign-off without wireframes**; the issue records the person's GitHub handle and reason. An agent can't sign off. |
| A new pattern needs a person's justification and a row in `docs/architecture/patterns.md` | Five, listed below. A person gives the reason in their own words, with their GitHub handle, in the pull request. An agent can't write it. |
| Architecture review on the plan, then on each diff (`.claude/skills/architecture-review/SKILL.md`) | The plan's result is below. |
| New shared Rust components | The upload control and progress bar, unless an existing component fits. A new one needs a person's justification. |
| Pilot features, never `is_superuser` | `staff` scope with a staff permission (section 04). |
| Tier 4 needs a person (`docs/operations/reversibility.md`) | A superuser presses Approve and Make public, and Approve on screenshots. Add publishing rows to that doc's map. |
| Celery standards (`backend/app/task_base.py`, `backend/app/queues.py`) | `AppTask`; the media queue routed by name prefix; beat entries with expiry (DM reminders, the reconciler, the retention sweep, the Instagram token refresh) and cron monitors on the last three. |
| Discord only through the outbox; DMs through `notify_user` | Section 06 and section 08. |
| Tests never reach the network | B2, YouTube, Instagram and the MCP clients are faked. Tests wrap parsing in `time_limit()` (`backend/app/testing.py`). |
| Test plan (`docs/testing/verification.md`) | A named test for each: the quota edges; each spec check (720p, low bitrate, no audio, a 3:01 vertical); deny deleting the file; a resumed upload never starting a second one; Make public deleting the file only after YouTube confirms; Discard deleting on both sides; a 21:9 or 720p screenshot refused; 11 screenshots refused; a 4K PNG rendered to a 1440 px JPEG under 8 MB; an Instagram retry after the publish call never posting twice; an expired container starting again; auto-deny at 30 days; `add_review` refused for a key without the media flag. |
| Docs | The feature doc, listed in `docs/README.md`. An agent-access page for the media tools. The media queue in `docs/architecture/celery-queues.md`, `dev.sh` and the root README. `docs/architecture/external-limits.md` entries for B2, YouTube and Instagram, plus host upload bandwidth and scratch disk. Rows in `docs/auth/feature-catalog.md`. `docs/creators/official-accounts.md` updated for the upload link and the Instagram account. |

**New patterns needing a person's justification (MVP):**

1. Object storage with presigned uploads, and presigned links for Instagram to fetch (B2 through boto3).
2. A browser upload straight to B2: an exception to "htmx owns server state".
3. Media probing and resizing (ffmpeg and Pillow) on its own queue and image.
4. An encrypted credential at rest (the YouTube upload and Instagram tokens).
5. An outbound publishing client that never posts twice: YouTube's resumable multi-GB uploads with the session saved
   on the row, Instagram's containers saved before publishing, a beat reconciler, and no task running past an hour.

### Architecture

An agent ran this review, not a person. It was run three times, each in a fresh agent given only the plan. Every finding from the third run is folded
into this MVP. Screenshots to Instagram were added after the third run, so the review runs again on the plan before
the issue is opened. What follows is the result from before screenshots were added.

```text
Architecture review (architecture-review skill) on plan docs/media/member-uploads-design.md, final MVP (17 Dec 2026):
- Patterns: reuses AppTask and queue routing, beat schedule with expiry, cron monitors, notify_user,
  Discord outbox, pilot features (auth_group and staff scopes), feature gates, one file per endpoint,
  typed responses, tests never reach the network, Rust components; the creators sync and announce.py
  for tracking. New (justification needed, none recorded yet): B2 presigned upload, browser PUT to B2,
  ffmpeg probing queue, encrypted credential, resumable publishing client.
- Scale: about 40 videos a month (busy 200); thousands of rows a year. Media worker at concurrency 2:
  the spec check and frame sheet take seconds over a signed URL; YouTube uploads are I/O, streamed in
  64 MB ranges, so memory stays flat. Uploads are off `community`.
- Limits: YouTube about 1-7 uploads a day vs 100 [verify]; Discord DMs well under 50 a day; B2 reads
  60-400 GB a month. No ESI or zKill.
- Docs: listed in section 13.
- Fixed (from earlier runs): no agent approve or publish tool; media toolset with its own key flag,
  settings and call log; publishing off `community`; saved upload sessions, reconciler, no
  double-upload; ranged streaming; signed Content-Length; deletes only after YouTube confirms; B2
  version-aware deletes; 30-day maximum age; Google OAuth client reuse; MultiFernet; scope cut to
  YouTube with an additive credential model, instead of migrating every creator token.
- Open: a person's justification for patterns 1-5; the production host's sustained upload speed,
  monthly bandwidth cap and free scratch disk (need the maintainer); the shape of the new site MCP
  (confirm when it lands); the number of superusers.
```

## 14 MVP build plan

| Step | What | Who |
| --- | --- | --- |
| 0 | **Accounts:** the B2 bucket, key, CORS and lifecycle rules. The Media submitter rank in Thinkspeak. The Google consent screen set to In production, and the channel verified for long videos. The Instagram account switched to professional and the Meta app created. Start the TikTok developer app and audit now, for later. | Superusers and Thinkspeak chiefs |
| 1 | **Issue:** a feature issue with a wireframe (or a person's sign-off) for the three screens, and the five pattern justifications from a person | A person, with an agent drafting |
| 2 | **Pull request 1, submissions:** the model, the presigned upload, the spec check and frame sheet, the media queue and worker, My submissions, retention, and the publishing setup page with its storage, encryption and worker steps | Agent build, superuser review |
| 3 | **Pull request 2, review and approval:** the MCP media toolset, the review skill, the approval page, superuser DMs, deny, auto-deny | Same |
| 4 | **Pull request 3, YouTube:** the encrypted upload credential and linking, resumable private upload, Make public and Discard, the reconciler, the instant creator item and DM | Same |
| 5 | **Pull request 4, Instagram screenshots:** the screenshot check and resize, the Instagram link and token refresh, posting single images and carousels, the Discord announcement | Same |
| 6 | **First real posts:** a Thinkspeak submitter sends a video and a screenshot set; an agent reviews them; a superuser approves, makes the video public, and posts the screenshots | People |

## 15 What people do, end to end

An agent can write the issue, the code, the tests, the pull request descriptions, the reviews, the docs and the exact
setup steps. It can't do anything below: each needs a person's own sign-in, money, judgement or authority. Secrets go
straight into production's environment, never into chat, the issue or the repository.

| # | Step | Who | Needed before |
| --- | --- | --- | --- |
| **Decide** | | | |
| P1 | Answer Q3, Q13 and Q14 (section "For reviewers"); Q1, Q2 and Q4 to Q8 are already agreed | Superusers; Thinkspeak chiefs for Q3 | The issue |
| P2 | Give the reason for each of the five new patterns, in your own words, with your GitHub handle (Q9) | A maintainer | The issue |
| P3 | Record the sign-off to build without wireframes (Q10): your GitHub handle and reason under "Signed off by" in the issue | The person who signed off | The issue |
| P4 | Say the agent may open the issue and the pull requests, and who is assigned | The person running the work | The issue |
| **Set up accounts** | | | |
| P5 | Create the Backblaze account (a card on file), a private bucket, and an application key limited to that bucket. The agent supplies the exact CORS and lifecycle rules to paste. | A superuser | Pull request 1 is deployed |
| P6 | In Google Cloud, on the creators app's project: turn on the YouTube Data API, add the `youtube.upload` scope, and set the consent screen to In production. Google may show an "unverified app" warning for that scope when we sign in; accepting it for our own channel is enough **[verify]**. | The Google Cloud project's owner | Pull request 3 is deployed |
| P7 | Verify the YouTube channel by phone (for videos over 15 minutes), and name the two people who can sign in to it (Q13) | The channel's owner | First long video |
| P8 | Switch @minmatarfleet on Instagram to a professional account; create a Meta developer app with the Instagram API with Instagram Login, and add the account to the app's roles (Q14) | The Instagram account's owner | Pull request 4 is deployed |
| P9 | Choose the Discord channel that announces Instagram posts | Superusers | Pull request 4 is deployed |
| P10 | Create the Media submitter rank in Thinkspeak and give it to the first submitters (Q3) | Thinkspeak chiefs | Launch |
| **Run production** | | | |
| P11 | Tell us the production server's upload speed, monthly bandwidth cap and free disk space (Q11) | The maintainer who runs production | Pull request 1 |
| P12 | Put the secrets in production's environment: the B2 key, the encryption key (the agent gives the command that makes one), and the Meta app's ID and secret; keep the encryption key with the backup keys | The maintainer | Each deploy that needs them |
| P13 | Add the media worker service to production's compose and deploy each merged pull request (migrations run on deploy) | The maintainer | Each pull request |
| P14 | Say which MCP the review tools join, and how its keys are made (Q12) | Whoever owns that MCP | Pull request 2 |
| **Review and merge** | | | |
| P15 | Review and merge pull requests 1 to 4. The agent opens them with passing checks and filled-in reviews, but can't approve or merge. | A maintainer | Each deploy |
| **Link and launch** | | | |
| P16 | Link the YouTube channel with upload access, and the Instagram account, in the Django admin, by signing in to each | The channel's and account's owners | First posts |
| P17 | Create an agent key with the media flag for reviews, or run the review skill from your own Claude session | A superuser | First review |
| P18 | Send the first video and the first screenshot set | A Media submitter | — |
| P19 | Approve them; watch the private video on YouTube and make it public; check the Instagram post | A superuser | — |

**The publishing setup page** (section 06) walks through P5, P6, P8, P9, P10, P12, P16 and P17 in order and shows
which are done, so these steps are done there once the pages exist.

**Timing.** P1 to P4 and P11 come first and take a meeting. P5 to P10 take an hour or two of clicking, by the
accounts' owners, and can happen while the code is built. After that, a person is needed only to merge, deploy, link
the accounts and press the buttons.

## 16 Risks

| # | Risk | Mitigation |
| --- | --- | --- |
| R1 | The YouTube token lapses (Google "Testing" mode, or a revoked grant), and publishing stops | The consent screen in production; a cron monitor on token use; an alert to superusers when Google refuses it; two people can re-link it |
| R2 | A leaked upload token lets someone post as the alliance | Encrypted at rest; superuser-only linking; the upload scope only |
| R3 | A copyright claim or strike on the channel | Music declared and checked; private first, with YouTube's copyright check seen before going public; monetisation off for videos with music at first |
| R4 | Posts fall outside CCP's (Fenris's) content rules | The notice on every video; nothing official-looking; nothing behind Patreon |
| R5 | A restart mid-upload loses or doubles a post | The saved session, the reconciler, and "retry continues, never restarts" |
| R6 | A 5 GB single upload fails on a slow connection | The submitter retries; multipart is the first follow-up after the MVP |
| R7 | Superusers become a bottleneck | Agent reviews do the reading and drafting; daily DMs; the 30-day cap |
| R8 | An agent key is misused | Agents can't approve or publish; the media flag is off by default; every call is logged; revoking the key stops it |
| R9 | A bad Instagram post goes out: there's no private step, and the API can't delete it | The approval page shows the exact JPEGs and caption; the button says it can't be undone; a person deletes it in the Instagram app |
| R10 | The Instagram token expires (60 days) and posting stops | A weekly refresh with a cron monitor; a DM to superusers when it fails; two people can re-link it |

## 17 Vendor facts to re-check before building

- **YouTube:** the separate upload quota (June 2026); unaudited projects no longer forced private (2 Nov 2026); the
  15-minute limit for unverified channels; that `videos.update` can flip private to public once processing finishes.
- **Instagram:** that our own professional account can post with Standard Access and no App Review; no Facebook Page
  needed with Instagram Login; the daily post limit (50 or 100); the carousel maximum (20); that the API can't delete a
  post.
- **B2:** that presigned PUT enforces a signed `Content-Length`; the "standard usage" terms behind free API calls.
- **CCP:** the rename to Fenris Creations, and the current Content Creation Terms, read in a browser.

