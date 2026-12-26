"""The People tab: who runs a campaign.

Diplomats are listed for anyone who may read the campaign. Coordinators and
fleet commanders are listed only for the campaign's members: its managers,
holders of one of its roles, and the Alliance, whose activity it counts.
"""

from __future__ import annotations

from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.endpoints import schemas
from campaigns.endpoints.base import router
from campaigns.endpoints.manage import _can_manage
from campaigns.endpoints.public import _get, _may_read
from campaigns.helpers import TAKE_PART_FEATURE
from campaigns.models import Campaign, CampaignRoleKind, CampaignRoleMember
from campaigns.services import roles as role_service
from groups.helpers.feature_access import can_use_feature

PUBLIC_KINDS = (CampaignRoleKind.DIPLOMAT,)
MEMBER_KINDS = (CampaignRoleKind.COORDINATOR, CampaignRoleKind.FC)
LABELS = {
    CampaignRoleKind.COORDINATOR: "Coordinators",
    CampaignRoleKind.FC: "Fleet commanders",
    CampaignRoleKind.DIPLOMAT: "Diplomats",
}


def is_member(user, campaign: Campaign) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    return (
        _can_manage(user, campaign)
        or bool(role_service.kinds_for(user, campaign))
        or can_use_feature(user, TAKE_PART_FEATURE)
    )


def people_out(campaign: Campaign, user) -> dict:
    member = is_member(user, campaign)
    kinds = (*MEMBER_KINDS, *PUBLIC_KINDS) if member else PUBLIC_KINDS
    holders: dict[str, list[dict]] = {kind: [] for kind in kinds}
    seen: set[tuple[str, object]] = set()
    for row in CampaignRoleMember.objects.filter(
        role__campaign=campaign, role__kind__in=kinds
    ).select_related("role"):
        # One line per person per role, whether Discord or the site added them.
        key = (
            row.role.kind,
            row.character_id or row.discord_user_id or f"row-{row.id}",
        )
        if key in seen:
            continue
        seen.add(key)
        holders[row.role.kind].append(
            {
                "character_id": row.character_id,
                "character_name": row.character_name or row.discord_name,
                "corporation_name": row.corporation_name,
                "alliance_name": row.alliance_name,
            }
        )
    return {
        "is_member": member,
        "groups": [
            {
                "kind": kind,
                "label": LABELS[kind],
                "people": sorted(
                    holders[kind], key=lambda person: person["character_name"]
                ),
            }
            for kind in kinds
        ],
    }


@router.get(
    "/{slug}/people",
    response={200: schemas.CampaignPeopleOut, 403: ErrorResponse, 404: None},
    auth=AuthBearer(),
)
def get_people(request, slug: str):
    """Coordinators and FCs for members; diplomats for everyone."""
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied
    return people_out(campaign, request.user)
