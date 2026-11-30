"""The ``[TICKER]`` in front of a Mumble name.

The alliance ticker when the pilot is in an alliance, so allies show which
alliance they fly for; the corporation ticker otherwise (NPC corps and
corps without an alliance).

The name is only what Murmur shows: logins, certificates and ACLs key on
the identity id, so a different ticker never locks anyone out. It takes
effect the next time the pilot connects.

Reading a name never calls ESI (Murmur waits on it at login). Tickers the
site has no row for are looked up when the pilot signs in, and the hourly
record rebuild fills in the ones still missing.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from eveonline.client import EsiClient
from eveonline.models import EveAlliance, EveCorporation

logger = logging.getLogger(__name__)

# ESI lookups per hourly fill, so a backlog never floods ESI.
FILL_BATCH = 100
# An identity ESI could not answer for (closed alliance) waits this long.
RETRY_AFTER = timedelta(hours=24)


def known_alliance_ticker(alliance_id) -> str:
    if not alliance_id:
        return ""
    return (
        EveAlliance.objects.filter(alliance_id=alliance_id)
        .values_list("ticker", flat=True)
        .first()
        or ""
    )


def known_corporation_ticker(corporation_id) -> str:
    if not corporation_id:
        return ""
    return (
        EveCorporation.objects.filter(corporation_id=corporation_id)
        .values_list("ticker", flat=True)
        .first()
        or ""
    )


def _esi_ticker(kind: str, entity_id: int) -> str:
    client = EsiClient(None)
    try:
        if kind == "alliance":
            response = client.get_alliance(entity_id)
        else:
            response = client.get_corporation(entity_id)
        if not response.success():
            return ""
        return str((response.results() or {}).get("ticker") or "")
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Voice: ESI %s ticker lookup failed for %s",
            kind,
            entity_id,
            exc_info=True,
        )
        return ""


def refresh_identity_tickers(identity, *, look_up: bool) -> bool:
    """Set the identity's stored tickers for its current ids.

    The site's own rows win. ``look_up`` allows ESI for ids the site has no
    row for and the identity has no ticker yet. Returns whether a field
    changed; the caller saves.
    """
    changed = False
    for kind, id_field, ticker_field, known in (
        ("alliance", "alliance_id", "alliance_ticker", known_alliance_ticker),
        (
            "corporation",
            "corporation_id",
            "corporation_ticker",
            known_corporation_ticker,
        ),
    ):
        entity_id = getattr(identity, id_field)
        current = getattr(identity, ticker_field)
        if not entity_id:
            ticker = ""
        else:
            ticker = known(entity_id) or current
            if not ticker and look_up:
                ticker = _esi_ticker(kind, entity_id)
        if ticker != current:
            setattr(identity, ticker_field, ticker)
            changed = True
    return changed


def fill_missing_tickers(limit: int = FILL_BATCH) -> int:
    """Look up tickers for identities that still have none. Returns how
    many identities changed."""
    # pylint: disable=import-outside-toplevel
    from django.db.models import F, Q
    from django.utils import timezone

    from voice.models import VoiceIdentity

    now = timezone.now()
    missing = (
        VoiceIdentity.objects.filter(
            Q(alliance_id__isnull=False, alliance_ticker="")
            | Q(corporation_id__isnull=False, corporation_ticker="")
        )
        .filter(
            Q(ticker_checked_at__isnull=True)
            | Q(ticker_checked_at__lt=now - RETRY_AFTER)
        )
        .order_by(F("ticker_checked_at").asc(nulls_first=True), "id")[:limit]
    )
    updated = 0
    for identity in list(missing):
        changed = refresh_identity_tickers(identity, look_up=True)
        identity.ticker_checked_at = now
        identity.save(
            update_fields=[
                "alliance_ticker",
                "corporation_ticker",
                "ticker_checked_at",
            ]
        )
        if changed:
            updated += 1
    return updated


def ticker_for(*, alliance_id, corporation_id, identity=None) -> str:
    """The tag for these ids, from site rows or the identity's stored
    tickers. Never calls ESI."""
    if alliance_id:
        ticker = known_alliance_ticker(alliance_id)
        if (
            not ticker
            and identity is not None
            and identity.alliance_id == alliance_id
        ):
            ticker = identity.alliance_ticker
        if ticker:
            return ticker
    ticker = known_corporation_ticker(corporation_id)
    if (
        not ticker
        and identity is not None
        and corporation_id
        and identity.corporation_id == corporation_id
    ):
        ticker = identity.corporation_ticker
    return ticker
