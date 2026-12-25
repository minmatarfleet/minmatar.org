"""Sentry setup for every backend process, and the task signals it reads.

One ``init_sentry`` for the web app, beat and the workers, so they share
sampling, filters and integrations. Beat and workers report to the Celery
project (``SENTRY_CELERY_DSN``, falling back to ``SENTRY_BACKEND_DSN``):
beat opens each cron check-in and the worker closes it, so both must talk
to the same project.

Sampling is tuned for a free plan and overridable per environment without
a code change:

- ``SENTRY_TRACES_SAMPLE_RATE`` (0.2): web requests and tasks.
- ``SENTRY_TICK_TRACES_SAMPLE_RATE`` (0.02): beat entries that run every
  minute or faster (zKill poll, fleet tracking, structure notifications).
- ``SENTRY_PROFILES_SAMPLE_RATE`` (0.1): share of traced transactions that
  are also profiled.
- ``SENTRY_LOGS_LEVEL`` (WARNING): lowest log level shipped to Sentry Logs.
- ``SENTRY_MAX_VALUE_LENGTH`` (4096): longest string kept in an event
  (messages, breadcrumbs, local variables). sentry-sdk 2.x keeps strings
  whole by default, and Sentry turns away an event over its size limit
  with HTTP 413, which the SDK counts as ``send_error``: in December 2026
  that was most Celery errors (about 180 to 360 a day, against a handful
  received).

Errors are not sampled: every exception and every ``logger.error`` is sent.

Cron monitors: beat check-ins go only to the schedules in
``CRON_MONITORED_SCHEDULES``, plus the character-sync schedule that does the
work in this ``CHARACTER_SYNC_MODE``; each monitor counts against the plan.
Beat only stops sending check-ins when a schedule leaves that list: the
monitor Sentry created stays active and reports a missed check-in on every
tick until it is disabled. ``manage.py cron_monitors`` lists those orphans
and disables (``--disable``) or deletes (``--delete``) them.
"""

from __future__ import annotations

import logging
import os
import re
import sys
from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import sentry_sdk
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.logging import LoggingIntegration

logger = logging.getLogger(__name__)

# Beat schedule names (keys of CELERYBEAT_SCHEDULE) that get a Sentry cron
# monitor. Queue health is first: it runs every minute on the fast lane, so
# a missed check-in means beat or the fast-lane workers are down or stuck.
CRON_MONITORED_SCHEDULES = (
    "[Queues] Monitor queue health",
    "[Campaigns] Close the week",
    "[Campaigns] Generate daily orders",
    "[Market] Fetch Market Item History",
    "[Capabilities] Load new SDE builds",
    "[Misc] Fitting and doctrine change history check",
    "[Publishing] Reconcile uploads and posts",
    "[Publishing] Send scheduled posts",
    "[Publishing] Delete leftover media files",
    "[Publishing] Refresh the Instagram token",
    "[Publishing] Refresh the TikTok token",
)

# Character sync runs from one of two schedules depending on
# CHARACTER_SYNC_MODE, and the other returns at once. Monitor the one doing
# the work: watching the scheduler in fanout mode only proved that a no-op
# ran, while the 4-hourly fan-out went unwatched and Sentry kept opening
# missed check-ins for its orphaned monitor (MINMATAR-CELERY-NZ).
# Switching modes orphans the other mode's monitor the same way: the
# scheduler's stayed active after fanout stopped checking in for it
# (MINMATAR-CELERY-P3). After changing CHARACTER_SYNC_MODE, run
# ``manage.py cron_monitors --disable``.
CHARACTER_FANOUT_SCHEDULE = (
    "[Characters] Update Characters (assets, skills, killmails)"
)
CHARACTER_SCHEDULER_SCHEDULE = "[Characters] Queue due character syncs"
CHARACTER_SYNC_MONITORS = {
    "fanout": (CHARACTER_FANOUT_SCHEDULE,),
    "shadow": (CHARACTER_FANOUT_SCHEDULE, CHARACTER_SCHEDULER_SCHEDULE),
    "scheduled": (CHARACTER_SCHEDULER_SCHEDULE,),
}

# Error events carry the queue as a tag, so issues can be filtered by
# queue. (Spans already get messaging.destination.name from the SDK.)
QUEUE_TAG = "celery.queue"


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    """A positive whole number from the environment, else ``default``."""
    try:
        value = int(os.environ.get(name, default))
    except ValueError:
        return default
    return value if value > 0 else default


def _env_level(name: str, default: int) -> int:
    value = os.environ.get(name)
    if not value:
        return default
    level = logging.getLevelName(value.upper())
    return level if isinstance(level, int) else default


def detect_component(argv=None) -> str:
    """ "beat", "worker" or "web", from the process command line."""
    argv = sys.argv if argv is None else argv
    if any(arg == "beat" for arg in argv[1:]):
        return "beat"
    if any(arg == "worker" for arg in argv[1:]):
        return "worker"
    return "web"


def dsn_for(component: str) -> str:
    backend = os.environ.get("SENTRY_BACKEND_DSN", "")
    if component in ("beat", "worker"):
        return os.environ.get("SENTRY_CELERY_DSN") or backend
    return backend


def init_sentry(
    component: str | None = None,
    dsn: str | None = None,
    environment: str | None = None,
):
    component = component or detect_component()
    sentry_sdk.init(
        dsn=dsn_for(component) if dsn is None else dsn,
        environment=environment or os.environ.get("ENV", "production"),
        integrations=[
            DjangoIntegration(),
            CeleryIntegration(
                monitor_beat_tasks=True,
                exclude_beat_tasks=[unmonitored_schedules_pattern()],
            ),
            LoggingIntegration(
                sentry_logs_level=_env_level(
                    "SENTRY_LOGS_LEVEL", logging.WARNING
                )
            ),
        ],
        traces_sampler=traces_sampler,
        profiles_sample_rate=_env_float("SENTRY_PROFILES_SAMPLE_RATE", 0.1),
        max_value_length=_env_int("SENTRY_MAX_VALUE_LENGTH", 4096),
        enable_logs=True,
        before_send=before_send,
        before_send_log=before_send_log,
        before_send_transaction=before_send_transaction,
    )
    sentry_sdk.get_global_scope().set_tag("component", component)


def monitored_schedules(mode: str | None = None) -> tuple[str, ...]:
    """Every schedule with a cron monitor in this character-sync mode.

    Read from the environment, as ``CHARACTER_SYNC_MODE`` is: Sentry starts
    before Django settings load. An unknown mode counts as fanout, as it
    does in ``eveonline.character_sync.sync_mode``.
    """
    if mode is None:
        mode = os.environ.get("CHARACTER_SYNC_MODE", "fanout")
    characters = CHARACTER_SYNC_MONITORS.get(
        mode, CHARACTER_SYNC_MONITORS["fanout"]
    )
    return CRON_MONITORED_SCHEDULES + characters


def unmonitored_schedules_pattern(mode: str | None = None) -> str:
    """One regex matching every schedule name not in the monitored list.

    The SDK treats ``exclude_beat_tasks`` as a block list; this inverts it.
    """
    names = "|".join(re.escape(name) for name in monitored_schedules(mode))
    return f"^(?!(?:{names})$).*"


def monitor_slug(name: str) -> str:
    """The slug Sentry gives the monitor a beat check-in creates.

    The SDK sends the schedule name as the slug and Sentry slugifies it:
    lower case, every run of other characters one hyphen. Sentry may also
    cut it short, which ``cron_monitor_schedule`` allows for.
    """
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def cron_monitor_schedule(monitor: dict, schedule_names) -> str | None:
    """The beat schedule a Sentry monitor was created for, if one matches.

    Matches the monitor's name, its exact slug, or a slug Sentry shortened
    (at least 20 characters, and the prefix of only one schedule's slug).
    Sentry caps monitor slugs (the fanout schedule's monitor is
    ``characters-update-characters-assets-skills-ki``), so a long schedule
    name only matches by prefix.
    """
    names = list(schedule_names)
    if monitor.get("name") in names:
        return monitor["name"]
    slug = monitor.get("slug") or ""
    if not slug:
        return None
    exact = [name for name in names if monitor_slug(name) == slug]
    if exact:
        return exact[0]
    if len(slug) < 20:
        return None
    prefixed = [name for name in names if monitor_slug(name).startswith(slug)]
    return prefixed[0] if len(prefixed) == 1 else None


def classify_cron_monitors(
    monitors, schedule_names, mode: str | None = None
) -> dict[str, list[tuple[dict, str | None]]]:
    """Sort Sentry cron monitors by whether beat still checks in for them.

    - ``monitored``: a schedule ``monitored_schedules(mode)`` includes.
    - ``orphaned``: a beat schedule that no longer sends check-ins, so an
      active monitor reports a missed check-in on every tick.
    - ``unknown``: no beat schedule matches (removed, renamed, or not
      ours); reported, never changed.
    """
    monitored = set(monitored_schedules(mode))
    result = {"monitored": [], "orphaned": [], "unknown": []}
    for monitor in monitors:
        schedule = cron_monitor_schedule(monitor, schedule_names)
        if schedule is None:
            result["unknown"].append((monitor, None))
        elif schedule in monitored:
            result["monitored"].append((monitor, schedule))
        else:
            result["orphaned"].append((monitor, schedule))
    return result


@lru_cache(maxsize=1)
def tick_task_names() -> frozenset[str]:
    """Tasks beat runs every minute or faster."""
    # pylint: disable=import-outside-toplevel
    from celery.schedules import crontab, schedule
    from django.conf import settings

    names = set()
    for entry in getattr(settings, "CELERYBEAT_SCHEDULE", {}).values():
        every = entry["schedule"]
        if isinstance(every, crontab):
            fast = len(every.minute) == 60 and len(every.hour) == 24
        elif isinstance(every, schedule):
            fast = every.run_every.total_seconds() <= 60
        else:
            fast = False
        if fast:
            names.add(entry["task"])
    return frozenset(names)


def traces_sampler(sampling_context: dict) -> float:
    parent = sampling_context.get("parent_sampled")
    if parent is not None:
        return float(parent)
    rate = _env_float("SENTRY_TRACES_SAMPLE_RATE", 0.2)
    job = sampling_context.get("celery_job")
    if job and job.get("task") in tick_task_names():
        return _env_float("SENTRY_TICK_TRACES_SAMPLE_RATE", 0.02)
    return rate


def is_expected_noise(logger_name, message) -> bool:
    """A log line that is an expected condition, not a fault.

    django-esi logs ERROR "Refresh impossible..." when a pilot revoked a
    token, then raises TokenInvalidError; refresh_or_delete deletes the
    token.
    """
    return (
        logger_name == "esi.models"
        and isinstance(message, str)
        and message.startswith("Refresh impossible")
    )


SENSITIVE_QUERY_PARAMS = frozenset(
    {
        "code",
        "code_verifier",
        "refresh_token",
        "access_token",
        "token",
        "state",
        "client_secret",
    }
)
SCRUBBED = "[Filtered]"


def scrub_query_string(query) -> str | list | None:
    """``query`` with the values of sign-in parameters replaced."""
    if isinstance(query, str):
        pairs = parse_qsl(query, keep_blank_values=True)
        return urlencode(
            [
                (k, SCRUBBED if k.lower() in SENSITIVE_QUERY_PARAMS else v)
                for k, v in pairs
            ],
            safe="[]",
        )
    if isinstance(query, list):
        return [
            [k, SCRUBBED if str(k).lower() in SENSITIVE_QUERY_PARAMS else v]
            for k, v in query
        ]
    if isinstance(query, dict):
        return {
            k: SCRUBBED if str(k).lower() in SENSITIVE_QUERY_PARAMS else v
            for k, v in query.items()
        }
    return query


def scrub_url(url: str) -> str:
    """``url`` with the values of sign-in query parameters replaced."""
    if "?" not in url:
        return url
    parts = urlsplit(url)
    return urlunsplit(
        parts._replace(query=scrub_query_string(parts.query) or "")
    )


def scrub_request(event) -> None:
    """Keep one-time codes and tokens out of the request Sentry stores."""
    request = event.get("request")
    if not isinstance(request, dict):
        return
    if isinstance(request.get("url"), str):
        request["url"] = scrub_url(request["url"])
    if "query_string" in request:
        request["query_string"] = scrub_query_string(request["query_string"])


def _frames(event) -> list[dict]:
    values = (event.get("exception") or {}).get("values") or []
    return [
        frame
        for value in values
        for frame in ((value or {}).get("stacktrace") or {}).get("frames")
        or []
    ]


def scrub_whereabouts(event) -> None:
    """Which pilot has which ship where stays out of Sentry: for errors in
    or under the idle assets pages, no local variables, no request body and no
    query, which has the search and the pilot (docs/idle-assets.md)."""
    request = event.get("request")
    request = request if isinstance(request, dict) else {}
    frames = _frames(event)
    if "/api/idle-assets" not in str(request.get("url")) and not any(
        str(frame.get("module")).startswith("idle_assets.") for frame in frames
    ):
        return
    request.pop("data", None)
    request.pop("query_string", None)
    if isinstance(request.get("url"), str):
        request["url"] = request["url"].partition("?")[0]
    for frame in frames:
        frame.pop("vars", None)


def before_send(event, hint):
    """Drop known noise before it counts against the error quota."""
    del hint
    logentry = event.get("logentry") or {}
    message = logentry.get("message") or event.get("message") or ""
    if is_expected_noise(event.get("logger"), message):
        return None
    scrub_request(event)
    scrub_whereabouts(event)
    return event


def before_send_transaction(event, hint):
    """Traces keep the request too, and before_send doesn't see them."""
    del hint
    scrub_request(event)
    scrub_whereabouts(event)
    return event


def before_send_log(log, hint):
    """The same filter for Sentry Logs, which before_send doesn't see."""
    del hint
    attributes = log.get("attributes") or {}
    if is_expected_noise(attributes.get("logger.name"), log.get("body")):
        return None
    return log


def tag_task_run(request) -> None:
    """Tag the task's Sentry scope with the queue it came from."""
    queue = (getattr(request, "delivery_info", None) or {}).get("routing_key")
    if queue:
        sentry_sdk.set_tag(QUEUE_TAG, queue)


def record_task_skip(task_name: str, reason: str) -> None:
    """Count deduped or skipped task copies (Sentry metric)."""
    try:
        sentry_sdk.metrics.count(
            "celery.task.skipped",
            1,
            attributes={"task": task_name, "reason": reason},
        )
    except Exception:  # pylint: disable=broad-exception-caught
        logger.debug("Could not record skip metric", exc_info=True)


def gauge(name: str, value: float, unit: str | None = None, **attributes):
    try:
        sentry_sdk.metrics.gauge(name, value, unit=unit, attributes=attributes)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.debug("Could not record gauge %s", name, exc_info=True)
