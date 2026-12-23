# External limits

The limits a feature has to fit inside: ESI's, Discord's, zKillboard's, and our own infrastructure's. The `architecture-review` skill (`.claude/skills/architecture-review/SKILL.md`) asks every pull request that adds a call or a schedule to show the numbers against this page. The patterns that enforce these limits are in [patterns.md](patterns.md).

The constants below are copied from the code named next to them; when they disagree, the code wins and this page is fixed.

## ESI

ESI enforces two limits independently (`backend/eveonline/esi_budget.py`):

- **The error limit**, app-wide: 100 non-2xx responses a minute across everything we run. Past it, ESI answers 420 to every call, from every worker, until the window resets. One noisy loop can stop character sync, campaign polls and the notification poller at once.
- **Token buckets** per ESI group × our application × character, over a rolling 15 minutes. A 2xx costs 2 tokens, a 3xx (a 304 from an ETag) costs 1, a 4xx costs 5, a 5xx costs nothing. When a bucket is empty ESI answers 429 with `Retry-After`.

`GROUP_LIMITS` holds the buckets we spend from. `esi_budget` refuses the last 20% of each (`RESERVE_RATIO`), holds every bucketed call when fewer than 20 errors are left in the minute (`ERROR_BUDGET_FLOOR`), and pauses a bucket, or all of them, for `Retry-After` (120 seconds when missing, 30 at least).

| Group | Tokens per 15 min | Full 2xx fetches per character |
| --- | --- | --- |
| `char-notification` | 15 | 7 |
| `char-killmail` | 30 | 15 |
| `char-social` (sending mail) | 600 | 300 |
| `factional-warfare` | 150 | 75 |
| `char-wallet` (character wallet, journal, transactions) | 150 | 75 |
| `corp-project` | 600 | 300 |
| `fleet` | 1,800 | 900 |
| `killmail` | 3,600 | 1,800 |
| `universe-names` | no bucket | error limit only |
| `universe` | no bucket | error limit only |
| character market orders (`/orders/`, `/orders/history/`) | no bucket | error limit only |

Rules:

- **Every ESI call goes through the client or `esi_request`** (`backend/eveonline/client.py`, `backend/eveonline/esi_http.py`), so its errors count against the shared error budget. Never bare `requests`.
- **Polling a bucketed group goes through `esi_budget`** (`can_spend`, `note_response`). Don't throttle with Celery's `rate_limit=`: it is per worker process, so the real rate changes with replicas and concurrency.
- **Cost a schedule before building it**: characters × calls per character × runs per 15 minutes, against the group's tokens, and expected errors (404s for deleted structures, 403s for lost roles) against the error limit. About 2,800 alliance characters have tokens (Nov 2026).
- **Use ETags** where ESI sends them; a 304 costs half a 200.
- **Fan out per character through character sync** (`backend/eveonline/character_sync.py`) instead of adding another all-characters loop. Its scheduler paces the whole population; [character-sync.md](character-sync.md) records what happened when each feature ran its own loop.
- **Stop a loop at the first rate-limited call.** django-esi keeps its own count of each operation's bucket (for example `corp-contract:<character_id>`) and refuses calls locally once it is empty. `EsiClient` turns that refusal into a 429 `EsiResponse` (`rate_limited()`, `retry_after`) and holds the bucket in `esi_budget` for django-esi's wait, so further calls on that bucket return 429 without calling ESI or logging. These local 429s carry `refused_locally`, and `esi_budget.note_response` skips them: nothing reached ESI, so they spend no tokens, count no error and do not replace the bucket's hold with the default `Retry-After`. A loop over contracts, characters or structures checks `rate_limited()` and leaves the rest for its next run, as the M-EXC contract ledger (`backend/buyback/helpers/contracts_ledger.py`) and market contract items (`backend/market/helpers/contract_items.py`) do. Before this, both kept calling one contract at a time against an empty bucket (#3396). A 420 stops the loop the same way. The contract ledger writes a contract's rows only when every line's `EveType` loaded: a contract with any rows counts as recorded and is never fetched again, so a partial write would lose the other lines. Such a contract is held for an hour (`UNRECORDED_RETRY_SECONDS`) before it is fetched again, so a type that never loads costs one corp-contract call and one type lookup an hour, not six.
- **Don't fetch what cannot change.** A contract's items are fixed once it is issued: the M-EXC ledger fetches items only for contracts it has no rows for, and updates recorded rows from the contract header.
- **A 403 or 404 repeated every run is a cost.** Stop asking for a character or structure that keeps failing (mark it, as `esi_suspended` does), don't retry it forever. `POST /universe/names/` answers 404 for a whole batch when one id is unknown: freight issuer names (`backend/freight/helpers/issuer_names.py`) split such a batch until the id is alone and store `""` for it.
- **Character wallet and orders** (the `wallet` and `orders` character sync sections, `backend/eveonline/helpers/characters/wallet.py`, [character-sync.md](character-sync.md)): once a day per character. Wallet reads the balance, the journal (paged, cached an hour) and transactions (cached an hour): 6 `char-wallet` tokens a run, plus 2 per extra journal page, against 150 per 15 minutes, and it stops at the first read ESI refuses. Orders reads `/orders/` (cached 20 minutes) and `/orders/history/` (paged, cached an hour), which have no bucket. About 2,800 characters × 5 calls is about 14,000 calls a day, about 146 per 15 minutes across the app. A run of `update_character` that forces every section (fanout mode, every 4 hours) skips both until they are due (`keep_interval_when_forced`). The market tools' `sync_character_attributed_orders` reads `/orders/` again every 30 minutes for Market-scoped market operators; that duplicate is accepted for now.
- **Character contract items** (the `contract_items` character sync section, `backend/eveonline/helpers/characters/contract_items.py`): one `char-contract` call (600 tokens per 15 minutes per character, shared with the contracts list) per contract, once, since items can't change after issue. At most 200 a run (400 tokens), newest first, and only for headers the contracts list returned in the last two days, so contracts ESI no longer lists cost no 404s. A 404 is asked once; any other 4xx (except 420/429) is asked at most three times per contract (`items_failures`), not every run, and two in a row stop the run, so a token refused for everything costs two errors a run. 420, 429, 5xx and client errors stop the run, as does a low app-wide error budget; django-esi refuses locally (429) once the bucket is low. ESI lists at most the last 30 days of contracts (up to 1,000), so a heavy trader's first backlog takes a few runs. After that it costs one call per new contract. The market and industry contract-item reads still call ESI for contracts whose items this section already stored.
- **FC fleet mail** (`backend/fleets/helpers/fleet_mail.py`, `fleets.tasks.send_fleet_mail_batch`, [fc-mail.md](../fleets/fc-mail.md)) sends from the FC's own character with their own token, so the `char-social` bucket is theirs alone: one send per batch of 50 recipients, batches 10 seconds apart (6 a minute at most, 12 tokens a minute against 600 per 15 minutes), at most 3 mails per fleet, so a 250-pilot fleet is 5 batches about 50 seconds. A refusal costs 5 tokens and counts toward the app-wide error limit: a 420/429, a held bucket or a low app-wide error budget (`esi_budget.pause_remaining`, `can_spend`, waits 60 seconds) defers the batch without using an attempt, other failures retry 3 times at most, a CSPA refusal is split down to the one pilot (at most about 6 extra sends per charging pilot) and never retried.
- **Campaign battle systems** (`campaigns.tasks.load_battle_systems`, `campaigns` queue): when a rebuilt battle names a solar system the map lacks, the task reads it from ESI through the client (system, then its constellation and region when new: at most 3 reads per system), checking `esi_budget.can_spend("universe")` (no bucket, error budget only). It runs only for missing systems, a handful ever; a system that keeps failing is queued again by the next 10-minute sweep, at most 6 calls an hour.
- **Corporations joining Associates** (`backend/applications/associate_checks.py`, [associates.md](../applications/associates.md)): read in the web request, because the CEO is waiting on the answer, with one attempt per call. Opening the page costs one affiliation call and one public call per corporation the pilot's characters are in outside our alliances; checking one adds the CEO's structures and customs offices (or the alliance's name). Only the CEO's own presses cost anything: a handful of requests a week. A token that can't list structures is asked again only when the CEO presses again.
- **LP on the seller's characters** (`backend/industry/helpers/character_lp.py`, [lp-buyback.md](../industry/lp-buyback.md)): read in the web request when a pilot opens Sell LP, one call per character (2 tokens of its own 150 per 15 minutes in `char-wallet`), at most 12 a load, kept 10 minutes (a failure 1 minute). It makes no call while everything is held (`esi_budget.pause_remaining`), and stops at the first 420, 429 or 5xx, or after 8 seconds; the pilot can always type the amount.
- **Build planner profit** (`backend/industry/helpers/build_profit.py`, [build-profit.md](../industry/build-profit.md)) makes no outside call: it plans from stored rows only (`stored_data()`), so a page view never waits on ESI or the SDE host.

## Discord

- **Never call Discord in a web request.** `DiscordClient` retries rate limits with exponential backoff, so one call can hold a web worker for minutes. Queue it with `backend/discord/outbox.py` or `notify_user` (`backend/notifications/service.py`). `backend/discord/test_request_path_guard.py` enforces it. The one exception is a read the page needs to render (a server's roles and channels on a tribe group's Chiefs tab): `RequestDiscordClient` in `backend/discord/client.py` makes one attempt with a 5 second timeout and turns a rate limit into a 502 instead of backing off. The agent MCP's tools call Discord in the request too (`backend/agent_access/discord_api.py`: one attempt, 8 seconds); `create_thread` is the longest, up to 14 calls, and starts no call after 20 seconds.
- **`DiscordClient` allows 5 calls a second per process.** With several worker processes the total is higher; Discord's own global limit applies to the bot as a whole.
- **DMs are paced cluster-wide**: a Redis token bucket at `NOTIFICATIONS_DISCORD_DM_RATE_PER_SECOND` (2 tokens a second by default), and a DM costs 2 (open the channel, then send), so about one DM a second. A fan-out spaces its sends with `paced_spacing` in `backend/notifications/rate_limit.py`. 500 DMs take about 12 minutes; say so in the design.
- **Post once; don't edit in a loop.** Editing a message on every poll spends a per-channel limit and gets the bot throttled. Intel and capital pings post once and are never edited. Intel task posts (`backend/intel/tasks.py`) are edited when one of their tasks changes status. A first post is retried by the 15-minute lapse run only after a failure that created no message (429, 503, connection never made), while the batch has an open task.
- **After action reports** ([after-action-reports.md](../fleets/after-action-reports.md)) take 2 calls to post and 3 per saved edit (read the thread, reopen it, edit), plus one per extra message of a long report. About 2 fleets finish a day (57 in 30 days, December 2026). Drafts never reach Discord. A thread is only renamed when its title changed (Discord allows two renames in ten minutes).
- **Application stall nudges** (`backend/applications/nudges.py`, [stall-nudges.md](../applications/stall-nudges.md)) read two endpoints per pending application thread each hour (about 15 threads, 30 reads) and post at most one message per thread per run, each step once per quiet stretch.
- **LP order tickets** (`backend/industry/helpers/lp_purchase_discord.py`, [lp-sales.md](../industry/lp-sales.md)) take 3 calls to open (thread, buyer added, message), 1 per step and 3 to finish: about 8 an order, some 800 a month at 100 orders. Orders without a ticket are one post through the outbox. Placing orders is limited to 20 an hour per pilot.
- **Associates tickets** (`backend/applications/associate_tickets.py`) take 3 calls to open (thread, CEO added, message) and at most 3 per step after that. A handful a week.
- **Publishing #news posts** (#3654): one channel post per approved story, sent by `publish_due` through the outbox
  at the story's time, never edited. With no #news channel set it isn't sent, and approvers are told once.
- **Corporation server member lists** (#3639, `backend/discord/guild_members.py`): every 30 minutes, and on a CEO's
  Refresh (at most once per server every 5 minutes), each server a corporation connected the bot to is read in pages of
  1,000 members, about one call per server. A send of invites to missing members is a paced DM fan-out, at most 200
  pilots, about a minute per 40.
- **Role changes are per member.** Syncing a role across 1,000 members is 1,000 calls; run it as a paced task, never in a request.

## zKillboard

- **Send the feed's User-Agent** on every call (`backend/feed/helpers/zkill_client.py`). zKillboard bans clients without one.
- **R2Z2** (the live stream, `backend/feed/helpers/r2z2.py`): wait 100 ms after a hit and 6 seconds after a 404 (no new sequence yet). A 429 or a ban stops polling for an hour (`backend/feed/constants.py`).
- **The zKill API** (history, backfills) has no published budget we rely on. Walk it one request at a time with a sleep between pages, as the backfills do, and never from a request.
- zKill returns full killmails; don't fetch each one again from ESI when the zKill payload has what you need.
- **Fleet history backfill** (`backend/fleets/helpers/fights/backfill.py`) pages each fleet group's monthly listing (`<group>ID/<id>/year/<y>/month/<m>/page/<n>/`), newest first, one request at a time with a 1.1 second sleep, up to 60 pages per group-month, until a page ends before the fleets it fills in. Group-months shared by a batch are paged once. It runs from `manage.py backfill_fleet_history` or the fleets admin action "Re-run fleet history backfill", which queues one `fleets.tasks.backfill_fleet_history` task per click (at most 50 fleets) on the `intel` queue: about 1 to 2 minutes for a fleet in one month, at most about 4 groups × 60 pages × 1.1 s (4.5 minutes) per month spanned.
- **Capital intel** (`backend/intel/capitals/sync.py`, `intel` queue, every 10 minutes) starts no new read after 5 minutes of a run (a month already started is finished), one request at a time with a 2.2 second sleep. For each tracked alliance it reads history a month at a time (12 listings, more when paged), then the current and previous month daily; per pilot, a stats read weekly and 6 listings once. A large alliance (about 600 capital pilots) is about 5,000 requests to load, about 3 hours of run time (6 on the clock); ten such alliances take days. A failed or refused request (no answer, or an error body) skips that pilot for a day or leaves the month for the next run, and three in a row end the run; a 403 or 429 ends it at once. The `intel` worker runs two tasks, so this and affiliation investigations can overlap, about 1.4 requests a second together. No ESI killmail reads. ESI is used for bulk affiliations (1,000 pilots a call; a batch is split only on a 400 or 404, never when ESI is down), names, and one alliance read per new target, in the task.
- **Campaign battle reports** (`backend/campaigns/services/battle_reports.py`) walk one system's `pastSeconds` list for each system in a report, up to 10 pages, from a task on the `campaigns` queue. zKill lists no times, so each mail the feed lacks costs one ESI killmail fetch (`killmail` group, 3,600 tokens per 15 minutes) to place it, kills after the fight included, with a 0.25 second sleep between them; only mails inside the fight's window are stored. Reads are capped at 300 per system (`max_fetches`), so a report costs at most 300 tokens per system, about 75 seconds. A fight older than `pastSeconds` reaches (7 days) is read from the system's monthly listing (`kills/solarSystemID/<id>/year/<y>/month/<m>/page/<n>/`) instead, which returns full mails with their times, 200 a page, newest first: no ESI reads. The walk gallops by page number (1, 2, 4, ...) and halves to the first page that reaches the fight, so a fight early in a busy month costs a few calls, then reads on until a page ends before it, one call a second, capped at 200 pages per month (more leaves the report `unavailable`). Campaign reports are added by hand, a few a day.
- **Battle reports at `/brs`** (`backend/battlereports/services/build.py`, `intel` queue, `docs/fleets/battle-reports.md`) are created by pilots, so their number is not "a few a day": each pilot has at most 5 building, the reports made from campaign battles ("View" on the Battles tab, no creator) have at most 5 building across every pilot (`campaigns/services/battle_report_link.MAX_BUILDING`), and a report rebuilds at most every 10 minutes. A build walks each system of each fight with the campaign walk above (`backfill_system_window`), at most 10 systems a report, and places at most 60 mails per system from ESI (`max_fetches`), each read spending the shared `esi_budget` ledger (`esi_group="killmail"`); pasted killmail ids the feed lacks cost one zKill `/killID/` call and one ESI read each, at most 200 a build, 1 second apart, also through the ledger. So one build spends at most 800 ESI reads (1,600 tokens, under half the `killmail` bucket's 3,600) and about 4 minutes of zKill calls (a window older than 7 days reads at most 30 monthly-listing pages per system-month, 1 second apart, instead of ESI); once `can_spend("killmail")` says no the build stops reading ESI and marks the report incomplete for a later rebuild. Worst case a build runs about 10 minutes (`exclusive` is 30); the `intel` worker's two slots are shared with capital intel and investigations. Typical builds (one fight, one or two systems inside the feed's 30 days) make a few zKill page calls and no ESI reads.
- **Campaign battle participants backfill** (`battles.backfill_participants`, run by hand with `manage.py rebuild_campaign_battles`, and for one battle when its battle report is imported, `battle_reports.py`) reads the raw mail from the feed first; only a mail the feed has purged (older than 30 days) costs one ESI killmail fetch (`killmail` group). Reads are 0.75 seconds apart (`ESI_BACKFILL_SLEEP`): 80 a minute, 2,400 of the group's 3,600 tokens per 15 minutes, so live pollers and battle reports keep a third. Each read spends the shared `esi_budget` ledger, and once `esi_budget.can_spend("killmail")` says no (bucket reserve, error budget, or a 420/429 pause) the rest of the run reads the feed only; running the command again retries what is still missing. `--no-esi` skips ESI. 10,000 purged mails take about two hours.

## br.evetools

- **No published API.** A battle report's systems and start time come from its page preview (`og:title`), read once per added report from a task with a 15-second timeout and the feed's User-Agent. It answers 404 to some server clients; the report then waits for its zKillboard related link instead of retrying.

## Sentry API

- **Operator-run only.** `manage.py cron_monitors` (`backend/app/management/commands/cron_monitors.py`) is the only caller: one list request per 100 monitors and one request per orphaned monitor it changes, by hand, with a 30-second timeout. Nothing calls the Sentry API from a request or a task. It needs `SENTRY_AUTH_TOKEN` ([celery-queues.md](celery-queues.md#cron-monitors)).

## Media publishing (B2, YouTube, Instagram, TikTok)

- **Backblaze B2**: the media worker reads a video once for the spec check, once for the frame sheet and once for the
  YouTube upload; cost and API-call terms are in [the design](../media/member-uploads-design.md), section 11. Signed links last 10 minutes (an hour for
  Instagram's fetch). Deletes are version-aware, so a deleted file is gone, not hidden.
- **YouTube Data API**: since June 2026 uploads have their own bucket of 100 a day [verify]; the alliance makes a few
  a week. Uploads go in 32 MB chunks, each run sending for at most 40 minutes, and resume from the saved session.
  Videos over 15 minutes need the channel verified by phone. The rest of the Google project's 10,000 units a day is
  shared with the creators app's hourly channel sync; publishing adds well under 100 units a post (a `videos.list` every
  10 minutes while YouTube processes it, then one 50-unit update or delete).
- **Instagram API** (Unified login, Graph API on `graph.facebook.com`): 50 or 100 posts a day per account (Meta's page
  gives both [verify]; a carousel counts as one). Containers expire after 24 hours; the site treats them as expired at
  23 and makes new ones. The business system user token has no refresh and usually no end date;
  `refresh_instagram_token` checks it weekly (one call) and warns 14 days before any end date. A Reel (`media_type`
  `REELS`, from a signed link to the file) is one post: Instagram fetches the video itself (at most 300 MB, 15 minutes,
  1920 px wide, AAC audio), and the reconciler publishes the container once its `status_code` is `FINISHED`.
- **TikTok Content Posting API** (draft uploads, scope `video.upload`, need TikTok's app review; direct posts, scope
  `video.publish`, are private until TikTok's Direct Post audit, and the creator info query allows 20 calls a minute per
  token, one per clip; a daily post cap (`spam_risk_too_many_posts`) waits like the draft cap): at most 5 unposted drafts per account in any 24 hours (`spam_risk_too_many_pending_share`; the
  upload waits and the reconciler tries again), 6 upload starts and 30 status checks a minute per token. Chunks are 5
  to 64 MB (the last up to 128 MB) and the upload address lasts an hour; the site sends 20 MB chunks of a clip of at
  most 500 MB in one run, and checks status once per clip every 10 minutes. Access tokens last hours and refresh
  tokens about a year (TikTok's page gives 2 hours and 180 days in prose and 24 hours and 365 days in its examples
  [verify]); the site reads both from each answer. A refresh issues a new refresh token and ends the old one, so it
  runs under a row lock. Scheduled clips start uploading at their slot, so several on one slot can meet the 5-drafts
  limit; they wait and the reconciler retries.
- **Post stats** (`read_post_stats`, every 4 hours): YouTube `videos.list` with `part=statistics`, 1 unit per 50
  videos, so 6 units a day until more than 50 are due at once. Instagram takes two calls a post (counts, insights; one
  without `instagram_manage_insights`): a post costs 12 a day in its first week, 2 a day until 90 days, then 2 a week.
  At 5 new posts a week that is about 235 calls a day after a year, spread over 6 runs, and a run reads at most 200
  posts per platform. Meta allows 4,800 calls times the account's impressions in each 24 hours [verify]. A rate-limit or sign-in answer ends the platform's run until the next one.
- **Scheduled posts** (`publish_due`, every 5 minutes): a few small indexed queries a run and one row lock per post
  that is due. A video with a slot uploads at approval and goes public at its time with one 50-unit update.
- **Host bandwidth and disk**: a 5 GB video is streamed in ranges (never written whole to disk), so the media worker's
  memory stays flat; the host's upload speed sets how long a big upload takes.

## Our infrastructure

- **Celery workers are finite.** Each queue has its own service in `docker-compose-prod.yml`, with fixed replicas and `--concurrency` (for example `eveonline`: 4 replicas × 4). A task that takes a minute and runs for every member ties up that queue for `members ÷ (replicas × concurrency)` minutes. Estimate it, and put long work on its feature's queue, never the fast lane ([celery-queues.md](celery-queues.md)).
- **Redelivery after an hour.** Redis hands a message out again when a worker held it past the one-hour visibility timeout. `AppTask` skips the second run; a task that runs longer than an hour still needs to be split.
- **Worker memory**: a worker with `--concurrency 4` stays under about 2 GB, and the container is killed at 3 GB. Don't load a whole table into memory; iterate with `.iterator()` or in chunks.
- **Redis is optional.** The site must render when the cache is down ([cached-aggregates.md](cached-aggregates.md)).
- **Production data is much larger than development data.** Estimate row counts from production with the `debug-production-readonly-db` skill before calling a query cheap. A request that scans months of fleet, killmail or market rows belongs in a cached rollup.
- **Deploys run old and new code side by side**, after the migrations have run ([deploys.md](deploys.md)). A migration must work with the code already running; a data migration on a large table must finish in reasonable time.
- **Installed desktop apps run old versions for months.** Desktop-facing endpoints change additively (`.claude/rules/desktop-release.md`).
