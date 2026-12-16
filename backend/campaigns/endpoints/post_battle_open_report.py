"""One endpoint: see the function below."""

from __future__ import annotations

from django.http import Http404

from app.errors import ErrorResponse
from authentication import AuthBearer
from battlereports.services import access

from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.public import _get, _may_read_public
from campaigns.models import CampaignBattle
from campaigns.services import battle_report_link


@router.post(
    "/{slug}/battles/{battle_id}/report",
    response={
        200: schemas.CampaignBattleReportLinkOut,
        201: schemas.CampaignBattleReportLinkOut,
        400: ErrorResponse,
        403: ErrorResponse,
        404: None,
        429: ErrorResponse,
    },
    auth=AuthBearer(),
)
def post_campaign_battle_open_report(request, slug: str, battle_id: int):
    """The battle's /brs report, made from its systems and time the first
    time a pilot opens it (201; it builds in the background, and its sides
    are named from the campaign's parties when the killmails are in).
    Making one takes what /brs takes (``fleets.view``); opening one that
    exists takes only the Battles tab."""
    campaign = _get(request, slug)
    denied = _may_read_public(request, campaign)
    if denied:
        return denied
    battle = CampaignBattle.objects.filter(
        campaign=campaign, id=battle_id
    ).first()
    if battle is None:
        raise Http404
    if battle.battle_report_id is None:
        if not access.may_create(request.user):
            return 403, {"detail": "Battle reports are for fleet pilots."}
        problem = battle_report_link.build_problem(battle)
        if problem:
            return 400, {"detail": problem}
        if battle_report_link.building_count() >= (
            battle_report_link.MAX_BUILDING
        ):
            return 429, {
                "detail": "Battle reports are busy: try again in a few minutes."
            }
    report, created = battle_report_link.open_report(battle)
    return (201 if created else 200), {
        "slug": report.slug,
        "status": report.shown_status,
    }
