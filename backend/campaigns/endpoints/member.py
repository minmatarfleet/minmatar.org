"""Endpoints a pilot uses: report a system, form up."""

from __future__ import annotations

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.endpoints.base import router
from campaigns.endpoints import schemas
from campaigns.helpers import TAKE_PART_FEATURE
from campaigns.models import (
    Campaign,
    CampaignEvent,
    CampaignStatus,
    CampaignSystem,
)
from campaigns.services import advantage, disclosure, stats
from groups.helpers.feature_access import require_feature

GANG_FEATURE = "campaigns.form_gang"

WRITABLE_STATUSES = (
    CampaignStatus.SCHEDULED,
    CampaignStatus.ACTIVE,
    CampaignStatus.PAUSED,
)


def _campaign(request, slug: str) -> Campaign:
    """By slug, or by public key while the campaign is undisclosed."""
    return disclosure.resolve(
        Campaign.objects.exclude(status=CampaignStatus.DRAFT),
        slug,
        request.user,
    )


def _may_act(request, campaign: Campaign, feature: str):
    """The feature, and a campaign the pilot may see that hasn't ended."""
    denied = require_feature(request.user, feature)
    if denied:
        return denied
    if not disclosure.sees_details(request.user, campaign):
        raise Http404
    if campaign.status not in WRITABLE_STATUSES:
        return 409, {"detail": f"campaign is {campaign.status}"}
    return None


@router.post(
    "/{slug}/systems/{system_id}/advantage",
    response={
        200: schemas.AdvantageResponse,
        403: ErrorResponse,
        409: ErrorResponse,
    },
    auth=AuthBearer(),
)
def report_advantage(
    request, slug: str, system_id: int, payload: schemas.AdvantageRequest
):
    """One tap from a pilot in space. ESI will not tell us this."""
    campaign = _campaign(request, slug)
    denied = _may_act(request, campaign, TAKE_PART_FEATURE)
    if denied:
        return denied

    campaign_system = get_object_or_404(
        CampaignSystem, campaign=campaign, id=system_id
    )

    reading, state_row = advantage.record_reading(
        campaign_system, request.user, payload.our_pct, payload.enemy_pct
    )
    state = advantage.as_card(state_row)

    return {
        "accepted": reading.status == "accepted",
        "status": reading.status,
        "our_pct": state["our_pct"],
        "enemy_pct": state["enemy_pct"],
        "net_pct": state["net_pct"],
    }


@router.post(
    "/{slug}/gangs",
    response={200: dict, 403: ErrorResponse, 409: ErrorResponse},
    auth=AuthBearer(),
)
def form_gang(request, slug: str, payload: schemas.GangRequest):
    """Four fields and a line. Anyone in the Alliance can start one."""
    campaign = _campaign(request, slug)
    denied = _may_act(request, campaign, GANG_FEATURE)
    if denied:
        return denied

    system = None
    if payload.solar_system_id:
        system = CampaignSystem.objects.filter(
            campaign=campaign, solar_system_id=payload.solar_system_id
        ).first()

    event = CampaignEvent.objects.create(
        campaign=campaign,
        kind=CampaignEvent.Kind.GANG_FORMED,
        occurred_at=timezone.now(),
        title=f"{stats.pilot_name(request.user.id)} is forming "
        f"{payload.ships}",
        body=payload.note,
        campaign_system=system,
        user=request.user,
        side="friendly",
        is_active=True,
        payload={
            "ships": payload.ships,
            "voice_channel_id": payload.voice_channel_id,
        },
    )
    return {"gang_id": event.id, "formed": True}
