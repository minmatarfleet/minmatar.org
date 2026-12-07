"""Record what happened when a Mumble login spent a connect token.

Connect on /voice hands off to Mumble, so a pilot who got in never comes back
to the page to say so. The server does see it: the voice service redeems the
token (``POST /api/voice/internal/redeem``) on the first login. Each redeem
is recorded two ways:

- a ``VoiceAuditEvent`` (``connected`` / ``connect_failed``), kept forever;
- a per-day counter in the cache (``counts()``, shown by
  ``manage.py voice_status``), for watching a form-up.

The audit row's character maps to the site user, so joins can be matched
against Connect presses on /voice.

Each carries the character, the fleet and, for a failure, the reason. Never
the token, the certificate hash or an IP address. Recording never fails a
login: errors are logged and the login goes on.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from django.core.cache import cache
from django.utils import timezone

from app.cache import cache_add, cache_get
from voice.connect import RedeemResult
from voice.models import VoiceAuditEvent

logger = logging.getLogger(__name__)

OUTCOME_CONNECTED = "connected"
OUTCOME_FAILED = "failed"

KEEP_DAYS = 35
COUNT_KEY = "voice:joins:{day}:{outcome}"
REASON_KEY = "voice:joins:{day}:failed:{reason}"
# Bounded: only these reasons get a counter of their own.
FAILURE_REASONS = (
    "no_token",
    "unknown_token",
    "spent_token",
    "expired_token",
    "certificate_taken",
)


def fleet_properties(published: dict | None) -> dict:
    """Which fleet the pilot connected for, from their published record.

    ``fleet_id`` is the preferred branch's fleet when the pilot is part of it
    or runs it (standing access as an FC or capital pilot doesn't count);
    ``fleet_ids`` lists every such fleet.
    """
    if not published:
        return {"fleet_id": None, "fleet_ids": [], "branch": None}
    joined = {
        int(branch): access["fleet_id"]
        for branch, access in (published.get("branches") or {}).items()
        if access.get("part_of_fleet") or access.get("commander")
    }
    preferred = published.get("preferred_branch")
    branch = preferred if preferred in joined else None
    if branch is None and len(joined) == 1:
        branch = next(iter(joined))
    return {
        "fleet_id": joined.get(branch) if branch is not None else None,
        "fleet_ids": sorted(set(joined.values())),
        "branch": branch,
    }


def event_properties(result: RedeemResult, published: dict | None) -> dict:
    props = {
        "character_id": result.character_id,
        "reason": result.reason,
        "has_certificate": result.has_certificate,
        **fleet_properties(published),
    }
    if result.ok:
        props["new_certificate"] = result.new_certificate
        props["admitted"] = bool(published and published.get("admitted"))
        props["access_reason"] = published.get("reason") if published else None
    return props


def record(result: RedeemResult, published: dict | None) -> None:
    """Record one redeem. ``published`` is the record sent back, if any."""
    try:
        _record(result, published)
    except Exception:  # pylint: disable=broad-except
        logger.exception("Could not record a voice join (%s)", result.reason)


def _record(result: RedeemResult, published: dict | None) -> None:
    props = event_properties(result, published)
    VoiceAuditEvent.record(
        (
            VoiceAuditEvent.KIND_CONNECTED
            if result.ok
            else VoiceAuditEvent.KIND_CONNECT_FAILED
        ),
        character_id=result.character_id,
        fleet_id=props["fleet_id"],
        **{
            key: value
            for key, value in props.items()
            if key not in ("character_id", "fleet_id")
        },
    )
    _count(result)


def _incr(key: str, ttl: int) -> None:
    """Count one; a cache outage loses the count, never the login."""
    if cache_add(key, 1, ttl):
        return
    try:
        cache.incr(key)
    except ValueError:  # expired between add and incr
        cache_add(key, 1, ttl)
    except Exception:  # pylint: disable=broad-except
        logger.warning("Voice join count failed for %s", key, exc_info=True)


def _count(result: RedeemResult, day: date | None = None) -> None:
    day = (day or timezone.now().date()).isoformat()
    ttl = KEEP_DAYS * 86400
    outcome = OUTCOME_CONNECTED if result.ok else OUTCOME_FAILED
    _incr(COUNT_KEY.format(day=day, outcome=outcome), ttl)
    if not result.ok and result.reason in FAILURE_REASONS:
        _incr(REASON_KEY.format(day=day, reason=result.reason), ttl)


def counts(days: int = 1, today: date | None = None) -> dict[str, dict]:
    """{day: {"connected": n, "failed": n, "<reason>": n}}, newest first."""
    today = today or timezone.now().date()
    result = {}
    for back in range(days):
        day = (today - timedelta(days=back)).isoformat()
        row = {
            outcome: cache_get(COUNT_KEY.format(day=day, outcome=outcome)) or 0
            for outcome in (OUTCOME_CONNECTED, OUTCOME_FAILED)
        }
        for reason in FAILURE_REASONS:
            value = cache_get(REASON_KEY.format(day=day, reason=reason))
            if value:
                row[reason] = value
        result[day] = row
    return result
