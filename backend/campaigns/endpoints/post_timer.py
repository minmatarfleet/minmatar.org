"""One endpoint: a third party adds a timer with a campaign timer token.

``docs/campaigns/timer-api.md`` is the guide we hand to the party.
"""

from __future__ import annotations

import logging
from datetime import timezone as dt_timezone

from django.db import transaction
from django.utils import timezone
from ninja.security import HttpBearer

from app.errors import ErrorResponse
from structures.helpers import get_generic_details
from structures.models import EveStructureTimer
from structures.router import _already_reported_timer, _timer_input_error

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.services import structures as structure_service
from campaigns.services import timer_tokens
from campaigns.services.discord_reports import REPORTING_STATUSES

logger = logging.getLogger(__name__)


class TimerTokenAuth(HttpBearer):
    """``Authorization: Bearer mtt_...``: a live campaign timer token."""

    def authenticate(self, request, token):
        return timer_tokens.find(token)


@router.post(
    "/{slug}/timers",
    response={
        200: schemas.CampaignTimerSubmitted,
        400: ErrorResponse,
        403: ErrorResponse,
        409: schemas.CampaignTimerSubmitConflict,
        429: ErrorResponse,
    },
    auth=TimerTokenAuth(),
    description=(
        "For parties outside the alliance: send a structure timer to one "
        "campaign with the timer API token its managers gave you "
        "(Authorization: Bearer mtt_...). Times are EVE time (UTC). "
        f"{timer_tokens.RATE_LIMIT} requests an hour per token. A timer "
        "already on the board (same structure and system, within 15 "
        "minutes) answers 409."
    ),
)
def post_campaign_timer(
    request, slug: str, payload: schemas.CampaignTimerSubmitRequest
):
    token = request.auth
    campaign = token.campaign
    if campaign.slug != slug:
        return 403, ErrorResponse(
            detail="This token is for a different campaign."
        )
    if timer_tokens.rate_limited(token):
        return 429, ErrorResponse(
            detail=f"Too many requests: {timer_tokens.RATE_LIMIT} an hour "
            "per token. Try again later."
        )
    timer_tokens.touch(token)
    if campaign.status not in REPORTING_STATUSES or not campaign.features.get(
        "timers"
    ):
        return 403, ErrorResponse(
            detail="This campaign isn't taking timers right now."
        )

    when = payload.timer
    if timezone.is_naive(when):
        when = timezone.make_aware(when, dt_timezone.utc)
    parsed = get_generic_details(
        payload.structure_name.strip(), payload.system_name.strip(), when
    )
    invalid = _timer_input_error(payload, parsed)
    if invalid:
        return 400, ErrorResponse(detail=invalid)

    existing = _already_reported_timer(parsed)
    if existing:
        on_board = existing.campaign_id == campaign.id or (
            campaign.structures.filter(timer=existing).exists()
        )
        return 409, {
            "detail": "Already reported",
            "timer_id": existing.id if on_board else None,
        }

    with transaction.atomic():
        timer = EveStructureTimer.objects.create(
            name=parsed.structure_name,
            state=payload.state,
            type=payload.type,
            timer=when,
            system_name=parsed.location,
            corporation_name=payload.corporation_name.strip(),
            alliance_name=(payload.alliance_name or "").strip() or None,
            fitting=payload.fitting or None,
            campaign=campaign,
            submitted_via=token,
        )
        structure_service.attach_timer(campaign, timer)

    logger.info(
        "Timer %d submitted to %s by %s (token %d)",
        timer.id,
        campaign.slug,
        token.party_name,
        token.id,
    )
    return {
        "id": timer.id,
        "campaign": campaign.slug,
        "name": timer.name,
        "type": timer.type,
        "state": timer.state,
        "system_name": timer.system_name,
        "timer": timer.timer,
        "submitted_by": token.party_name,
    }
