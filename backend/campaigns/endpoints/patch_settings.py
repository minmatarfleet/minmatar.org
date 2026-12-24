"""One endpoint: see the function below."""

from __future__ import annotations


from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer

from campaigns.services import disclosure
from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_manage, _denied
from campaigns.endpoints.settings_helpers import _settings
from campaigns.models import (
    COORDINATOR_SCOPES,
    Campaign,
    CampaignStatus,
    feature_field,
)
from manage_hub.changes import saving


def _track_pause(campaign: Campaign, status: str, fields: list) -> None:
    """Stamp when a campaign pauses; clear it when it leaves the pause."""
    paused = status == CampaignStatus.PAUSED
    if paused and campaign.paused_at is None:
        campaign.paused_at = timezone.now()
        fields.append("paused_at")
    elif not paused and campaign.paused_at is not None:
        campaign.paused_at = None
        fields.append("paused_at")


def _apply_disclosure(campaign: Campaign, payload, fields: list) -> str:
    """Undisclose or disclose, and set what coordinators see. Returns an
    error message, or "" when the payload is fine."""
    if payload.undisclosed is not None:
        campaign.undisclosed = payload.undisclosed
        fields.append("undisclosed")
    if payload.coordinator_scopes is not None:
        unknown = set(payload.coordinator_scopes) - set(COORDINATOR_SCOPES)
        if unknown:
            return f"unknown scopes: {sorted(unknown)}"
        campaign.coordinator_scopes = [
            scope
            for scope in COORDINATOR_SCOPES
            if scope in payload.coordinator_scopes
        ]
        fields.append("coordinator_scopes")
    return ""


def _apply_ally_fleets(
    campaign: Campaign, payload, fields: list, user
) -> tuple[int, str] | None:
    """Where allied FCs' fleets ping, and whether SRP covers them
    (docs/campaigns/ally-fleets.md). Picking the alliance channel takes the
    right to schedule alliance fleets, as picking any fleet audience does.
    Returns (status, message) for a refused payload, else None."""
    # pylint: disable=import-outside-toplevel
    from fleets.models import EveFleetAudience
    from fleets.tasks import queue_fleet_schedule_refresh
    from groups.helpers.feature_access import can_use_feature

    audience_id = payload.ally_fleet_audience_id
    if (
        audience_id is not None
        and (audience_id or None) != campaign.ally_fleet_audience_id
    ):
        if not can_use_feature(user, "fleets.create"):
            return 403, "Only alliance FCs pick where allied fleets ping."
        if (
            audience_id
            and not EveFleetAudience.objects.filter(
                id=audience_id, hidden=False
            ).exists()
        ):
            return 400, f"no fleet audience {audience_id}"
        campaign.ally_fleet_audience_id = audience_id or None
        fields.append("ally_fleet_audience")
        # Allied fleets read the channel live; so does the #schedule message,
        # refreshed after this request commits.
        queue_fleet_schedule_refresh()
    if payload.ally_fleet_srp is not None:
        campaign.ally_fleet_srp = payload.ally_fleet_srp
        fields.append("ally_fleet_srp")
    return None


def _apply_timeline(campaign: Campaign, payload, fields: list) -> str:
    """The lead-up phases (the whole list), the campaign's own phase and
    the first-visit notice. Returns an error message, or "" when fine."""
    if payload.phases is not None:
        for phase in payload.phases:
            if phase.end_at <= phase.start_at:
                return f"{phase.title}: the end must be after the start."
        campaign.phases = [
            {
                "title": phase.title.strip(),
                "description": phase.description.strip(),
                "start_at": phase.start_at.isoformat(),
                "end_at": phase.end_at.isoformat(),
            }
            for phase in sorted(payload.phases, key=lambda p: p.start_at)
        ]
        fields.append("phases")
    for name in ("phase_title", "phase_description", "notice_title"):
        value = getattr(payload, name)
        if value is not None:
            setattr(campaign, name, value.strip())
            fields.append(name)
    if payload.notice_md is not None:
        campaign.notice_md = payload.notice_md.strip()
        fields.append("notice_md")
    return ""


# Not "/{slug}": ninja pins a path's position at its first registration, and
# that pattern has to stay behind /entities and /overlay in public.py.
@router.patch(
    "/{slug}/settings",
    response={
        200: schemas.CampaignSettingsOut,
        400: ErrorResponse,
        403: ErrorResponse,
    },
    auth=AuthBearer(),
)
def patch_campaign(request, slug: str, payload: schemas.CampaignPatchRequest):
    """Rename, reschedule, switch features, or move a campaign between
    draft and live."""
    campaign = disclosure.campaign_or_404(request.user, slug)
    if not _can_manage(request.user, campaign):
        return _denied(request.user)

    if payload.status is not None and payload.status not in (
        CampaignStatus.values
    ):
        return 400, {"detail": f"unknown status: {payload.status}"}
    if (
        payload.status == CampaignStatus.PAUSED
        and campaign.status != CampaignStatus.PAUSED
        and not campaign.is_faction_warfare
    ):
        return 400, {"detail": "Only faction warfare campaigns can pause."}
    start_at = payload.start_at or campaign.start_at
    end_at = payload.end_at or campaign.end_at
    if end_at <= start_at:
        return 400, {"detail": "The end must be after the start."}

    fields = []
    for name in ("name", "tagline", "description_md", "status"):
        value = getattr(payload, name)
        if value is not None:
            setattr(campaign, name, value)
            fields.append(name)
    if payload.status is not None:
        _track_pause(campaign, payload.status, fields)
    if payload.features is not None:
        for feature, value in payload.features.dict().items():
            if value is not None:
                setattr(campaign, feature_field(feature), value)
                fields.append(feature_field(feature))
    error = _apply_disclosure(campaign, payload, fields) or _apply_timeline(
        campaign, payload, fields
    )
    if error:
        return 400, {"detail": error}
    refused = _apply_ally_fleets(campaign, payload, fields, request.user)
    if refused:
        return refused[0], {"detail": refused[1]}
    campaign.start_at = start_at
    campaign.end_at = end_at
    with saving(request.user, campaign):
        campaign.save(update_fields=fields + ["start_at", "end_at"])
    return _settings(campaign)
