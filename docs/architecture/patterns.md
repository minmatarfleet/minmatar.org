# Architecture patterns

The patterns this codebase already has for recurring problems. Before building a mechanism, find its row here and use it. The `architecture-review` skill (`.claude/skills/architecture-review/SKILL.md`) checks every pull request it applies to against this list.

**A new pattern needs a person's justification.** A new pattern is a second way to do something a row already covers, or a mechanism other features will copy: a new queue convention, cache scheme, locking helper, transport for an external API, auth check or frontend state model. The pull request's "Architecture review" section must say why the existing pattern couldn't be used. A person gives that reason and their GitHub handle; an agent asks for it and records their words, as for shared Rust components (`.claude/rules/pull-requests.md`). The same pull request adds the pattern's row here and documents it.

Limits imposed by ESI, Discord, zKillboard and the infrastructure are in [external-limits.md](external-limits.md).

## Backend: work and scheduling

| Pattern | Use it for | Doc / rule | Code | Enforced by |
| --- | --- | --- | --- | --- |
| `AppTask` and queue routing | Every Celery task: dedupe, redelivery skip, `expires`/`cooldown`/`exclusive` instead of hand-rolled locks; routing by name prefix, never `queue=` | [celery-queues.md](celery-queues.md), `.claude/rules/celery-tasks.md` | `backend/app/task_base.py`, `backend/app/queues.py` | `backend/app/tests/test_queue_standards.py` |
| Fast lane | A task someone is waiting on that finishes in seconds and never fans out | [celery-queues.md](celery-queues.md) | `FAST_TASKS` in `backend/app/queues.py` | `backend/app/tests/test_queue_standards.py` |
| Beat schedule | Periodic work; entries every 15 minutes or faster expire | `.claude/rules/celery-tasks.md` | `backend/app/settings_celery.py` | `backend/app/tests/test_beat_schedule.py` |
| Cron monitors | A scheduled job whose silent failure would hurt; retire a monitor beat stopped checking in for with `manage.py cron_monitors` | [celery-queues.md](celery-queues.md#cron-monitors) | `CRON_MONITORED_SCHEDULES` in `backend/app/monitoring.py`, `backend/app/management/commands/cron_monitors.py` | review |
| Cached rollups | Any aggregate that scans months of rows: computed by Celery, read from the cache, page renders without it | [cached-aggregates.md](cached-aggregates.md) | `CachedRollup` in `backend/app/cache.py` | review |
| Stored snapshot tables | A Celery-built per-entity snapshot that an endpoint reads whole (LP store offer economics, reactions tracker): rebuilt on a schedule with `replace_with_bulk_create`, served from the table | [cached-aggregates.md](cached-aggregates.md) | `IndustryLpStoreOfferEconomics` (`backend/industry/helpers/lp_store_offer_economics_rebuild.py`), `IndustryReactionSnapshot` (`backend/industry/helpers/reaction_profit.py`), `replace_with_bulk_create` in `backend/eveonline/helpers/db_sync.py` | review |
| Redis-tolerant cache calls | Request code reading or writing the cache | [cached-aggregates.md](cached-aggregates.md) | `cache_get`/`cache_set`/`cache_add` in `backend/app/cache.py` | review |
| Feed rollups | Numbers derived from the killmail feed | [feed-and-rollups.md](feed-and-rollups.md) | `backend/feed/rollups/` | review |
| Character sync sections | Refreshing per-character ESI data on an interval, with audiences that speed it up | [character-sync.md](character-sync.md) | `backend/eveonline/character_sync.py` | review |

## Backend: external services

| Pattern | Use it for | Doc / rule | Code | Enforced by |
| --- | --- | --- | --- | --- |
| ESI through the client | OpenAPI operations; `results()` for every page | `.claude/rules/django-esi-client.md` | `backend/eveonline/client.py` | review |
| ESI raw transport | ESI routes the OpenAPI client doesn't cover; never bare `requests` | `.claude/rules/django-esi-client.md` | `esi_request` in `backend/eveonline/esi_http.py` | review |
| ESI budget | Polling or fan-out that spends a rate-limited ESI group; pauses on 420/429 | [external-limits.md](external-limits.md) | `backend/eveonline/esi_budget.py` | review |
| zKillboard client | zKill API and R2Z2 calls with the required User-Agent; pacing stays with the caller | [feed-and-rollups.md](feed-and-rollups.md) | `backend/feed/helpers/zkill_client.py` | review |
| Notifications | Any message to a person (Discord DM, EVE mail): preferences, rate limit, delivery record; `ask_helpful` for Was this helpful? feedback on a type's DMs, `ask_yes_no` for a question answered with Yes / No buttons | [../notifications/README.md](../notifications/README.md) | `notify_user` in `backend/notifications/service.py` | `backend/discord/test_request_path_guard.py` |
| Discord outbox | Channel posts and DMs that aren't notifications; never Discord in a web request | [../notifications/README.md](../notifications/README.md) | `backend/discord/outbox.py` | `backend/discord/test_request_path_guard.py` |
| Stored Discord message | A channel post that is edited as its subject changes: store the message id, one sender at a time, claimed under a row lock, with Discord called outside it; retry a first post only when nothing was surely posted | [../intel/tasks.md](../intel/tasks.md#discord-posts) | `sync_intel_task_post` in `backend/intel/tasks.py` | review |
| Mail from a pilot's own character | EVE mail a pilot writes and sends as themselves (FC fleet mail), not a site notification: the pilot's own `esi-mail.send_mail.v1` token, batches of 50 recipients as rows with their own retry and CSPA split, paced by the sender's `char-social` bucket and the ESI error budget. Justified by @bearthatcares (#3678): "FCs mail fleet members from their own character" and "we might need to let them batch and send to all fleet members" | [../fleets/fc-mail.md](../fleets/fc-mail.md) | `backend/fleets/helpers/fleet_mail.py`, `send_fleet_mail_batch` in `backend/fleets/tasks.py` | `backend/fleets/test_fleet_mail.py` |
| Paced fan-out | Sending many DMs or mails: spacing from the token bucket | [../notifications/README.md](../notifications/README.md) | `paced_spacing` in `backend/notifications/rate_limit.py` | review |
| Page preview read | A third-party site with no API whose page preview (`og:title`) carries what we need: read once from a task, short timeout, never retried; a link we can parse is the fallback | [external-limits.md](external-limits.md#brevetools) | `read_brtools_preview` in `backend/campaigns/services/battle_reports.py` | review |
| Tests never reach the network | Seed or fake ESI, zKill and Discord | `.claude/rules/testing.md` | `backend/app/test_network_guard.py` | the guard itself |

## Backend: data and API

| Pattern | Use it for | Doc / rule | Code | Enforced by |
| --- | --- | --- | --- | --- |
| Soft delete | Domain rows that are removed but kept | `.claude/rules/soft-delete.md` | `MinmatarSoftDeleteModel` in `backend/app/models/soft_delete.py` | review |
| Expand, then contract migrations | Schema changes during zero-downtime deploys: add in one release, drop in a later one | [deploys.md](deploys.md) | `backend/*/migrations/` | review, migration tests |
| One file per endpoint | New endpoint packages | `.claude/rules/one-file-per-endpoint.md` | `backend/*/endpoints/` | `backend/app/tests/test_one_file_per_endpoint.py` |
| Typed responses and generated types | Every endpoint has a Ninja schema; the website's types are generated from it | `.claude/rules/api-types.md` | `frontend/app/src/types/generated/openapi.json` | `backend/app/tests/test_openapi_schema.py` |
| Agent MCP pilot sign-in | An AI agent acting as a pilot: OAuth 2.1 for MCP, tools by the pilot's rights through one `authorize()`, every tool in the permission matrix. Justified by @bearthatcares (#3591): "allow players to login with their Minmatar Fleet accounts (realistically, just a discord proxy) so that we can provide tasks based on their permissions and abilities. This will allow us to treat the current actions as they are for superusers like BearThatCares", so admin tools are tied to `is_superuser` in code, an exception to the Pilot features row. Admin-minted service keys stay for unattended agents | [../auth/agent-pilot-sign-in.md](../auth/agent-pilot-sign-in.md) | `backend/agent_access/oauth.py`, `backend/agent_access/pilot.py` | `backend/agent_access/tests/test_pilot_permissions.py` |
| Scoped API tokens for outside parties | A party that isn't a pilot (an ally's or third party's tool) writing to one object: a token a feature holder mints for it, stored as SHA-256, shown once, revocable, rate limited with the shared token bucket. The endpoint checks the token, not pilot features. Justified by @bearthatcares (#3573): "Allies and third parties run their own timer tools and need to post timers to one campaign without a pilot account; a revocable token scoped to that campaign and party is the least access that does it." | [../campaigns/timer-api.md](../campaigns/timer-api.md) | `backend/campaigns/services/timer_tokens.py`, `TimerTokenAuth` in `backend/campaigns/endpoints/post_timer.py` | `backend/campaigns/tests/test_timer_tokens.py` |
| Pilot features | Access checks in endpoints, never `has_perm` or `is_superuser` | [../auth/authorization.md](../auth/authorization.md) | `require_feature` in `backend/groups/helpers/feature_access.py` | review |
| Pilot tasks | Something a pilot or team must do | [../tasks/README.md](../tasks/README.md) | `backend/taskboard/rules.py` | review |
| Intel tasks | Intel tasks are scouting requests from Strategic FCs to the Intel scouts, so they live with the intel tools. The task board doesn't fit: any scout must be able to take a task (group shared tasks are chiefs-only), Strategic FCs and fleet commanders create them (not only leaders), a task holds a system, structure, urgency and results, and scouting goes stale in hours. | [../intel/tasks.md](../intel/tasks.md) | `backend/intel/services/tasks.py` | review |
| Desktop contract | Endpoints the desktop app calls change additively; payloads pinned by contract files | `.claude/rules/desktop-release.md` | `backend/app/contracts.py`, `desktop/src/main/api.js` | contract tests |
| Stable links | Website paths the backend or desktop link to | `.claude/rules/desktop-release.md` | `backend/app/links.py`, `desktop/src/main/web_routes.js` | `backend/app/tests/test_links.py` |
| Object storage with presigned links | Large member files: the browser uploads with a signed PUT, Instagram fetches with a signed GET, version-aware deletes. Justified by @bearthatcares (#3607): "This is new functionality to unlock a new feature." | [../media/README.md](../media/README.md) | `backend/publishing/storage.py` (B2 through boto3) | `backend/publishing/tests/` (FakeStorage) |
| Browser upload straight to storage | Files too large to pass through the site: the page's script PUTs to the signed links with progress; an exception to "htmx owns server state". Justified by @bearthatcares (#3607): "This is new functionality to unlock a new feature." | [../media/README.md](../media/README.md) | `frontend/app/src/helpers/media_upload.ts`, `frontend/app/src/pages/api/media.ts` | `frontend/app/testing/helpers/media_upload.test.ts` |
| Media probing on its own queue | ffprobe, ffmpeg frames and Pillow resizes, on the `media` queue in an image with ffmpeg. Justified by @bearthatcares (#3607): "This is new functionality to unlock a new feature." | [celery-queues.md](celery-queues.md) | `backend/publishing/probe.py`, `backend/publishing/specs.py` | `backend/publishing/tests/test_specs.py` |
| Encrypted credential at rest | A platform token the site posts with (YouTube upload, Instagram, TikTok): MultiFernet with `PUBLISHING_ENCRYPTION_KEYS`, never shown or typed on a page. Justified by @bearthatcares (#3607): "This is new functionality to unlock a new feature." | [../media/README.md](../media/README.md) | `backend/publishing/crypto.py`, `backend/publishing/credentials.py` | `backend/publishing/tests/test_publishing.py` |
| Publishing client that never posts twice | Outbound posts that can't be undone: the YouTube resumable session, the Instagram containers and the TikTok publish_id are saved on the row before sending, a beat reconciler resumes them, no task runs past an hour. Justified by @bearthatcares (#3607): "This is new functionality to unlock a new feature." | [../media/README.md](../media/README.md) | `backend/publishing/youtube.py`, `backend/publishing/instagram.py`, `backend/publishing/tiktok.py`, `reconcile_publishing` | `backend/publishing/tests/test_publishing.py`, `backend/publishing/tests/test_tiktok.py` |

## Frontend

| Pattern | Use it for | Doc / rule | Code | Enforced by |
| --- | --- | --- | --- | --- |
| htmx owns server state | Fetching, mutating or re-rendering server data: server-rendered partials, never Alpine `fetch()` | [../frontend-design.md](../frontend-design.md), `.claude/rules/frontend-design.md` | `frontend/app/src/helpers/swap_init.ts` | review, conventions tests |
| Lazy partials | Deferred page sections | [../frontend-design.md](../frontend-design.md) | `frontend/app/src/components/blocks/LazyPartial.astro` | review |
| Rust components | Every piece of UI; a new shared component needs a person's justification | `.claude/rules/frontend-design.md` | `frontend/app/rust/library.ts`, `frontend/app/rust/CATALOG.md` | `scripts/check_pull_request.py`, Rust tests |
| Feature gates | Access to pages, partials, nav and buttons | [../auth/frontend-feature-gating.md](../auth/frontend-feature-gating.md) | `frontend/app/src/helpers/gates.ts`, `frontend/app/src/json/feature_gates.json` | review |

## Adding a row

1. A person justifies the new pattern in the pull request (above).
2. Add a row in the right table: what it is for, the doc that explains it, the code, and what enforces it.
3. Write or update that doc. If code can check the rule, add the check (as `test_queue_standards.py` does) and name it under "Enforced by".
