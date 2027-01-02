# Cached aggregates

Pages such as the corporation profile, the product insights tab and the tribe About and Activity tabs show numbers that scan months of fleet attendance, killmails, skills or market history. On development data these queries look fast; on production data they took long enough to time a page out (the corporation page returned 502s when its aggregates ran per request). The rule: **a heavy aggregate is computed by Celery and only read in a request.** `backend/app/cache.py` holds the shared helper.

## The cache may fail

Redis is an accelerator, not a dependency. `cache_get`, `cache_set`, `cache_add` and `cache_delete` in `app/cache.py` log a warning and carry on when the cache raises, so a page renders without cached data instead of returning a 500. Use them instead of `django.core.cache.cache` in request code. (`eveonline/helpers/corporations/safe_cache.py` re-exports them for older imports.)

## CachedRollup

`app.cache.CachedRollup` is one cached value family: a key template, a TTL, a refresh-lock template and, for heavy rollups, the function that queues a refresh.

```python
STATS = CachedRollup(
    key="corporation_profile_stats:v6:{corporation_id}",
    ttl=6 * 60 * 60,
    lock_key="corporation_profile_stats:refreshing:{corporation_id}",
    lock_ttl=10 * 60,
    enqueue=_queue_refresh,   # queues the Celery task for these params
)
```

The templates are filled from the keyword arguments of each call. Pick one request-path policy per rollup:

| Policy | Use for | On a miss |
| --- | --- | --- |
| `get_or_queue(**params)` | Heavy scans | Never computes. The first caller queues one refresh (`cache.add` on the lock makes it single-flight across processes) and every caller gets `None` until the refresh calls `store(value, **params)`, which also releases the lock. The page renders without the data, or with an explicit warming state as the tribe Activity tab does (`warming: true`). |
| `get_or_compute(compute, **params)` | Light queries that are fine in a request | One caller computes and stores; concurrent callers wait up to `wait_seconds` for its result, then compute themselves. If the cache is down, everyone computes. |

Users today:

| Rollup | Module | Policy | Refreshed by |
| --- | --- | --- | --- |
| Corporation profile stats | `eveonline/helpers/corporations/stats_cache.py` | queue | `refresh_corporation_profile_stats`, every 2 hours |
| Supply Chain: every product's ISK moved, and each product's insights | `industry/helpers/product_insights.py` | queue | `refresh_product_insights_task`, every 2 hours (one pass stores both, under one lock) |
| Tribe About page | `tribes/helpers/about.py` | queue | `warm_tribe_about_pages`, every 3 hours |
| Tribe group Activity tab | `tribes/helpers/showcase.py` | queue | `warm_tribe_group_showcases`, twice an hour |
| Mining group's month | `tribes/helpers/mining_month.py` | queue | `warm_tribe_mining_months`, twice an hour |
| Inferred monthly sales and volume | `market/helpers/inferred_sales_monthly.py`, `market/helpers/inferred_sales_monthly_volume.py` | compute | On request |
| Where a coalition fights | `intel/standings/fights.py` | compute | On request, for an hour; the key holds its alliances, so a change counts again |
| Corporation timezone pilots (logo row order) | `eveonline/helpers/corporations/prime_timezones.py` | compute | On request |
| Corporation quiz candidates | `recruitment/quiz_corporations.py` | compute, 5 minutes | On request |
| Market endpoint responses | `market/endpoints/cache.py` | compute | On request |
| Build planner profit | `industry/helpers/build_profit.py` | compute, 5 minutes | On request |
| Build planner decryptors | `industry/helpers/build_profit.py` | compute, 5 minutes | On request, from the Invention tab |
| Build planner refiners | `industry/helpers/build_profit.py` | compute, 5 minutes | On request, from the Refining tab and the header's hint |
| Materials of an order's ship | `industry/helpers/order_supply.py` | compute, 24 hours | On request, from an order's Coordinators tab |
| Build planner batch sizes | `industry/helpers/build_profit.py` | compute, 5 minutes | On request, from the header's hint |
| How likely invited pilots are to come | `fleets/helpers/invite_chance.py` | queue | `refresh_invite_chances`, every day |
| Ships worth building | `industry/helpers/build_ideas.py` | queue | `refresh_build_ideas_task`, every hour |
| What to restock in Amamake (items and contracts) | `market/helpers/restock.py` | compute, 5 minutes | On request |
| Market seeding: items and fits | `market/helpers/seeding/items.py`, `fits.py` | compute, 1 hour | `refresh_market_seeding`, every 5 minutes; on request after a miss |
| Market seeding: the live report (30 full days) | `market/helpers/seeding/report.py` | compute, 1 hour | On request |
| Buyback wallet balance and 30-day turnover | `buyback/helpers/stock_stats.py` | compute, 5 minutes | On request |

## Conventions

- **Version the key** (`...:v2:...`) and bump the version whenever the cached shape changes, so a deploy never reads the old shape.
- **TTL longer than the refresh interval** for queued rollups, so a scheduled refresh replaces the value before it expires and readers rarely see a miss.
- **Lock TTL** a little longer than the refresh takes. If a worker dies, the lock blocks new refreshes until it expires.
- **Shared locks**: a pass that stores many values under one lock calls `store(..., release=False)` for each and `release()` once at the end.
- **Celery tasks that must not overlap** (a slow run still going when the next is due) use `@app.task(exclusive=<seconds>)` (see [celery-queues.md](celery-queues.md)) or `app.locks.single_flight`, which hold an owner token so a late run never releases its successor's lock. If the cache is down they run unguarded rather than not at all.

## Stored snapshot tables

When an endpoint reads a whole per-entity list that Celery builds (LP store offer economics, the reactions tracker,
who is on a corporation's Discord server), store it as rows instead of a cache value: rebuild one entity's rows with
`replace_with_bulk_create` (`backend/eveonline/helpers/db_sync.py`) and serve them from the table. Say when a snapshot
can't be trusted rather than serving it: `backend/discord/guild_members.py` marks a server's list unusable after a
failed or empty read, or once it is older than two hours, so a cut-short list never reads as "everyone is missing".

## Adding a heavy aggregate

1. Write `compute_...()` that builds the whole value from the database. Keep it out of the request path.
2. Define a `CachedRollup` with a versioned key, a TTL, a lock and an `enqueue` that queues the refresh task.
3. Add a task that computes and calls `store(...)`, and schedule it in `app/settings_celery.py` more often than the TTL.
4. In the endpoint, call `get_or_queue(...)` and return an explicit warming state on `None`; the frontend shows it instead of an error.
5. Check the query cost against production-scale data (`production_readonly`, read only), not just the dev database.
