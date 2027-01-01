"""The Discord DMs: one to the pilot when they are flagged, one to their CEO
when they say they aren't a dual citizen. Neither ever fails the change."""

import logging

from django.contrib.auth.models import User

from app.links import account_url, site_url
from applications.discord import application_url
from applications.models import open_application_for_user
from dual_citizens.models import DualCitizenFlag
from eveonline.helpers.alliances import member_corporations
from eveonline.helpers.characters import user_primary_character
from eveonline.helpers.corporations.permissions import ceo_user
from eveonline.helpers.corporations.slugs import corporation_slug
from eveonline.models import EveCharacter, EveCorporation
from notifications.service import notify_user
from notifications.types import dual_citizens as types

logger = logging.getLogger(__name__)


def notify_flagged(flag: DualCitizenFlag) -> None:
    linked = flag.linked_character
    context = {
        "url": account_url(),
        "linked": linked.character_name if linked else "",
    }
    _send(flag.user, types.FLAGGED_KEY, context, str(flag.pk))


def notify_ceo(flag: DualCitizenFlag) -> None:
    corporation, url = _where_decided(flag.user)
    ceo = ceo_user(corporation) if corporation else None
    if ceo == flag.user:
        # Nobody decides about themselves.
        ceo = flag.flagged_by
    if ceo is None:
        # Leaders still see the answer on the Members tab.
        logger.info("No CEO to tell about dual citizen flag %s", flag.pk)
        return
    main = user_primary_character(flag.user)
    context = {
        "pilot": main.character_name if main else flag.user.username,
        "answer": flag.answer,
        "url": url,
    }
    # They may answer again after linking a character.
    once = f"{flag.pk}-{flag.answered_at}"
    _send(ceo, types.NOT_ONE_KEY, context, once)


def _where_decided(user: User) -> tuple[EveCorporation | None, str]:
    """The pilot's corporation with us and its Members tab, or the one they
    are applying to and their application."""
    main = user_primary_character(user)
    ids = list(
        EveCharacter.objects.filter(
            user=user, corporation_id__isnull=False
        ).values_list("corporation_id", flat=True)
    )
    if main is not None and main.corporation_id:
        ids.insert(0, main.corporation_id)
    ours = {
        c.corporation_id: c
        for c in member_corporations().filter(corporation_id__in=ids)
    }
    for corporation_id in ids:
        if corporation_id in ours:
            corporation = ours[corporation_id]
            slug = corporation_slug(corporation.name)
            return corporation, site_url(
                f"/alliance/corporations/{slug}/#members"
            )
    application = open_application_for_user(user)
    if application is None:
        return None, ""
    return (
        EveCorporation.objects.filter(
            corporation_id=application.corporation_id
        ).first(),
        application_url(application),
    )


def _send(user: User, key: str, context: dict, once: str) -> None:
    try:
        notify_user(user, key, context, idempotency_key=f"{key}-{once}")
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("Dual citizen notice failed for flag %s", once)
