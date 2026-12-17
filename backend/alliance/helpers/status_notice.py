"""Tell a pilot their community status changed (promoted off trial, put on
leave, taken off leave) with one Discord embed from the Minmatar Fleet bot.

Called after an officer's change succeeds on the corp Members tab, single
or bulk. Automatic changes (an affiliation leaving the Alliance) and the
admin CSV upload stay silent. The history row of the change is the dedupe
key, so a retried task never sends twice while a later change still sends.
"""

from __future__ import annotations

import logging

from django.contrib.auth.models import User

from app.links import site_url, upcoming_fleets_url
from discord.models import DiscordUser
from eveonline.helpers.alliances import alliance_corporations
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCorporation
from groups.models import UserCommunityStatus, UserCommunityStatusHistory
from notifications.service import notify_user
from notifications.types import community

logger = logging.getLogger(__name__)

_ACTIVE = UserCommunityStatus.STATUS_ACTIVE
_TRIAL = UserCommunityStatus.STATUS_TRIAL
_ON_LEAVE = UserCommunityStatus.STATUS_ON_LEAVE


def notice_kind(from_status: str | None, to_status: str) -> str | None:
    """Which notice a move sends, or None for moves pilots aren't told
    about here (alumni has its own DM)."""
    if to_status == _ON_LEAVE and from_status != _ON_LEAVE:
        return community.ON_LEAVE
    if from_status == _TRIAL and to_status == _ACTIVE:
        return community.PROMOTED
    if from_status == _ON_LEAVE and to_status == _ACTIVE:
        return community.BACK_ACTIVE
    if from_status == _ON_LEAVE and to_status == _TRIAL:
        return community.BACK_ON_TRIAL
    return None


def _corporation_for(
    target: User, corporation: EveCorporation | None
) -> EveCorporation | None:
    """The pilot's own corp, whose CEO they message when they're back.

    The Members tab that made the change can be another corp's: a superuser
    or the People Team works from any tab. That corp is only used when the
    pilot's main isn't in an alliance corp (no main, or a main outside the
    alliance whose alt the tab's corp holds)."""
    primary = user_primary_character(target)
    if primary is not None and primary.corporation_id:
        own = (
            alliance_corporations()
            .filter(corporation_id=primary.corporation_id)
            .first()
        )
        if own is not None:
            return own
    return corporation


def _url(kind: str, corporation: EveCorporation | None) -> str:
    if kind == community.ON_LEAVE and corporation is not None:
        # pylint: disable-next=import-outside-toplevel
        from eveonline.helpers.corporations.slugs import corporation_slug

        return site_url(
            f"/alliance/corporations/{corporation_slug(corporation.name)}/"
        )
    return upcoming_fleets_url()


def notify_status_change(
    target: User,
    from_status: str | None,
    to_status: str,
    corporation: EveCorporation | None = None,
) -> bool:
    """Queue the notice for this change. True when one was queued. Never
    raises: a notice must not undo the status change."""
    kind = notice_kind(from_status, to_status)
    if kind is None:
        return False
    try:
        if not DiscordUser.objects.filter(user=target).exists():
            logger.info(
                "No status notice for %s (no Discord link)", target.username
            )
            return False
        change = (
            UserCommunityStatusHistory.objects.filter(
                user=target, to_status=to_status
            )
            .order_by("-changed_at", "-pk")
            .first()
        )
        if change is None:
            return False
        corporation = _corporation_for(target, corporation)
        ceo = corporation.ceo if corporation is not None else None
        context = {
            "kind": kind,
            "ticker": corporation.ticker if corporation is not None else "",
            "ceo": ceo.character_name if ceo is not None else "",
            "from_trial": from_status == _TRIAL,
            "url": _url(kind, corporation),
        }
        return bool(
            notify_user(
                target,
                community.STATUS_CHANGED_KEY,
                context,
                idempotency_key=f"community-status-{change.pk}",
            )
        )
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("Status notice failed for %s", target.username)
        return False
