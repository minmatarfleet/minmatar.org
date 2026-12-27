"""Celery queues: what each one is for, and which tasks go where.

This module is the only place that decides a task's queue. Task decorators,
beat entries and ``apply_async`` call sites never pass ``queue=``; the
router in ``app.celery`` asks ``queue_for_task`` instead, which also covers
``send_task`` and beat. ``app/tests/test_queue_standards.py`` enforces it.

- ``celery`` (the default queue) is the fast lane: critical work someone is
  waiting on that finishes in seconds. A task only runs there when it is
  listed in ``FAST_TASKS``. Keep that list short.
- Every other task runs on its feature's queue, picked by the longest
  matching prefix in ``ROUTES``.

See docs/architecture/celery-queues.md for the standards and for adding a
queue.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

FAST_LANE = "celery"


@dataclass(frozen=True)
class QueueSpec:
    name: str
    purpose: str
    # Oldest message waiting longer than this raises a Sentry warning.
    max_wait_seconds: int
    # How long a queued copy holds its dedupe lock when the task sets no
    # ``expires``. Short on fast queues, so a lost message can't block the
    # next copy for long.
    dedupe_ttl_seconds: int


QUEUES: dict[str, QueueSpec] = {
    spec.name: spec
    for spec in (
        QueueSpec(
            FAST_LANE,
            "Fast lane: critical, user-facing work that finishes in seconds",
            max_wait_seconds=60,
            dedupe_ttl_seconds=5 * 60,
        ),
        QueueSpec(
            "feed",
            "zKillboard feed: live poll, rollups, clusters, affiliations",
            max_wait_seconds=2 * 60,
            dedupe_ttl_seconds=5 * 60,
        ),
        QueueSpec(
            "intel",
            "Intel affiliation database: sightings, zKill investigations, capital pilots",
            max_wait_seconds=30 * 60,
            dedupe_ttl_seconds=60 * 60,
        ),
        QueueSpec(
            "fleets",
            "Fleet tracking, implants, NPSI calendars, fleet reports",
            max_wait_seconds=2 * 60,
            dedupe_ttl_seconds=10 * 60,
        ),
        QueueSpec(
            "campaigns",
            "FW campaigns: sweeps, polls, stats, lifecycle",
            max_wait_seconds=15 * 60,
            dedupe_ttl_seconds=60 * 60,
        ),
        QueueSpec(
            "eveonline",
            "ESI sync for characters, corporations, structures, tokens, SDE",
            max_wait_seconds=30 * 60,
            dedupe_ttl_seconds=60 * 60,
        ),
        QueueSpec(
            "notifications_esi",
            "Character notifications: the minute poll, per-character fetches "
            "and structure pings. Kept off eveonline so the bulk character "
            "sync can't hold them past their 60-second and 10-minute expiry",
            max_wait_seconds=5 * 60,
            dedupe_ttl_seconds=10 * 60,
        ),
        QueueSpec(
            "market",
            "Market orders, contracts, prices, history, moon revenue",
            # The daily item-history fan-out (12:15 UTC) queues one task per
            # tracked type (~3,500), drained at 1/s per worker by its
            # rate_limit: about 30 minutes of expected backlog.
            max_wait_seconds=60 * 60,
            dedupe_ttl_seconds=60 * 60,
        ),
        QueueSpec(
            "industry",
            "Industry orders and jobs, LP store, LP and item buyback",
            max_wait_seconds=30 * 60,
            dedupe_ttl_seconds=60 * 60,
        ),
        QueueSpec(
            "voice",
            "Fleet voice on Mumble: grants, leases, published access records",
            max_wait_seconds=60,
            dedupe_ttl_seconds=5 * 60,
        ),
        QueueSpec(
            "media",
            "Member media: spec checks and frame sheets (ffmpeg), YouTube "
            "uploads, Instagram posts. Kept off community, so a multi-GB "
            "upload never holds up Discord or groups work",
            max_wait_seconds=30 * 60,
            dedupe_ttl_seconds=60 * 60,
        ),
        QueueSpec(
            "community",
            "Discord, groups, tribes, applications, content and upkeep",
            max_wait_seconds=30 * 60,
            dedupe_ttl_seconds=60 * 60,
        ),
    )
}

# Critical work someone is waiting on. A task belongs here only when all
# three hold: a person or a live event is waiting on it, it finishes in a
# few seconds (one Discord or notification call, no ESI sync), and it never
# fans out. Everything else goes to its feature queue.
FAST_TASKS = frozenset(
    {
        # Discord outbox and notification delivery
        "discord.outbox.post_discord_message_task",
        "discord.outbox.send_discord_dm_task",
        # A saved after action report: a few Discord calls for one thread,
        # and its FC is waiting for the link.
        "fleets.tasks.sync_fleet_aar_post",
        "notifications.tasks.deliver_notification",
        # Discord threads for something a pilot just did
        "applications.tasks.sync_application_thread_task",
        "applications.tasks.notify_application_transferred_task",
        "applications.tasks.close_deleted_application_thread_task",
        # A CEO's page waits for the ticket's link; one thread, no fan-out
        "applications.tasks.open_associate_ticket_task",
        "applications.tasks.update_associate_ticket_task",
        # A buyer's page waits for the ticket's link; one thread, no fan-out
        "industry.tasks.open_lp_purchase_ticket_task",
        "industry.tasks.update_lp_purchase_ticket_task",
        "buyback.discord_tasks.notify_buyback_purchase_created_task",
        "buyback.discord_tasks.notify_buyback_purchase_status_changed_task",
        "buyback.discord_tasks.close_buyback_purchase_thread_task",
        "industry.tasks.notify_lp_buyback_order_created_task",
        "industry.tasks.notify_lp_buyback_order_status_changed_task",
        "industry.tasks.notify_lp_buyback_order_claimed_task",
        "industry.tasks.notify_lp_buyback_order_claims_released_task",
        "industry.tasks.notify_lp_buyback_order_cancelled_task",
        "industry.tasks.close_lp_buyback_discord_thread_task",
        "industry.tasks.emit_order_created_notification",
        # A CEO just added the bot and Settings waits for the first invite
        # (a few Discord calls for one corporation, no fan-out)
        "eveonline.tasks.corporations.refresh_corporation_discord_bot",
        # A tribe chief just added the bot and the form waits for the
        # role list (a few Discord calls for one server, no fan-out).
        "discord.tasks.snapshot_guild_roles_task",
        # Kept for messages the previous release queued: it now only
        # queues one refresh_board per board channel. Nothing queues it.
        "fleets.tasks.update_fleet_schedule",
        # One channel's board message (one edit, no fan-out)
        "discord.tasks.refresh_board",
        # One registered channel's start ping, useless late
        "discord.tasks.post_channel_ping",
        # Kept for messages the previous release queued, as above.
        "campaigns.tasks.refresh_campaign_board",
        "fleets.tasks.nudge_missing_signups",
        # A pilot joined a tribe and is waiting for the Discord role
        "tribes.tasks.sync_external_guild_for_membership",
        # A chief just handled the work a task points at and the task list
        # should drop it (a few count queries for one rule, no fan-out)
        "taskboard.tasks.sync_task_rule",
        # Measures every queue, so it must not wait behind any of them
        "app.tasks.monitor_queue_health",
    }
)

# Task-name prefix -> queue. The longest matching prefix wins.
ROUTES: dict[str, str] = {
    "feed.": "feed",
    "fleets.": "fleets",
    # The admin's fleet history backfill walks zKill for minutes: keep it off
    # the fleets queue's 30-second live ticks.
    "fleets.tasks.backfill_fleet_history": "intel",
    "intel.": "intel",
    # A battle report build walks zKill for minutes, like the history
    # backfill.
    "battlereports.": "intel",
    "campaigns.": "campaigns",
    "achievements.": "campaigns",
    "eveonline.": "eveonline",
    "structures.": "eveonline",
    # One message for each capital that can undock again.
    "universe.": "community",
    "eveonline.tasks.notifications.": "notifications_esi",
    "structures.tasks.process_structure_notifications": "notifications_esi",
    "esi.": "eveonline",
    "eveuniverse.": "eveonline",
    "market.": "market",
    "freight.": "market",
    "moons.": "market",
    # zKill and ESI killmail reads, like the feed.
    "moons.tasks.sync_metenox_kills": "feed",
    "industry.": "industry",
    # Rebuilds a table from fleets, killmails and skills for a minute or so.
    "idle_assets.": "industry",
    "buyback.": "industry",
    "discord.": "community",
    "groups.": "community",
    "tribes.": "community",
    "learning.": "community",
    "manage_hub.": "community",
    "applications.": "community",
    "notifications.": "community",
    "reddit.": "community",
    "creators.": "community",
    "reminders.": "community",
    "surveys.": "community",
    "exits.": "community",
    "alliance.": "community",
    "fittings.": "community",
    "srp.": "community",
    "capabilities.": "community",
    "timezones.": "community",
    "taskboard.": "community",
    "app.": "community",
    "agent_access.": "community",
    # Reads the start of a few pictures from Reddit and YouTube.
    "posts.": "community",
    "publishing.": "media",
    "voice.": "voice",
    # Celery's built-ins (backend_cleanup, chord_unlock)
    "celery.": "community",
}

# Where a task with no route goes. test_queue_standards fails for any
# registered task that lands here, so this only catches send_task names.
FALLBACK_QUEUE = "community"


def matched_route(task_name: str) -> str | None:
    """The queue a task routes to, or None when nothing matches."""
    if task_name in FAST_TASKS:
        return FAST_LANE
    best = ""
    for prefix in ROUTES:
        if task_name.startswith(prefix) and len(prefix) > len(best):
            best = prefix
    return ROUTES[best] if best else None


def queue_for_task(task_name: str) -> str:
    queue = matched_route(task_name)
    if queue is None:
        logger.warning(
            "No queue route for %s; sending it to %s",
            task_name,
            FALLBACK_QUEUE,
        )
        return FALLBACK_QUEUE
    return queue


def route_task(name, args, kwargs, options, task=None, **kw):
    """Celery router (``task_routes``) backed by the registry above."""
    del args, kwargs, options, task, kw
    return {"queue": queue_for_task(name)}
