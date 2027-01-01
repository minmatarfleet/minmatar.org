"""Shared by the campaign roles endpoints (Coordinator, FC, Diplomat, Recon).

Discord decides (``services.roles``). Managers and role holders read the
rosters; managers and Coordinators add, remove and sync; managers point a
role at a Discord role.
"""

from __future__ import annotations

from django.core.cache import cache

from app.errors import ErrorResponse
from campaigns.services import disclosure
from campaigns.endpoints import schemas
from campaigns.endpoints.manage import _can_edit, _can_manage, _denied
from campaigns.models import (
    Campaign,
    CampaignRoleKind,
    CampaignRoleMember,
)
from campaigns.services import invite_mail, role_suggestions
from campaigns.services import roles as role_service
from notifications.eve_mail import MailState

LABELS = dict(CampaignRoleKind.choices)


def _campaign(request, slug: str):
    """The campaign and what the caller may do, or a 403/404."""
    campaign = disclosure.campaign_or_404(request.user, slug)
    manager = _can_manage(request.user, campaign)
    # The roster names pilots and their Discord accounts: managers and the
    # roles that add and remove role holders read it, not every role.
    if not manager and not _can_edit(request.user, campaign, "roles"):
        return campaign, None, _denied(request.user)
    return campaign, manager, None


def _id(value) -> str | None:
    return str(value) if value else None


def _cached_server_ids(campaign: Campaign) -> set[int]:
    """Discord ids on the campaign's own server, from the suggestions
    cache only (never asks Discord in a request)."""
    rows = cache.get(role_suggestions.cache_key(campaign)) or []
    return {row["discord_user_id"] for row in rows}


def _owner_discord_ids(members) -> dict[int, int]:
    """Character id -> the Discord id of the site user who owns it (None
    when they haven't linked Discord)."""
    # pylint: disable-next=import-outside-toplevel
    from eveonline.models import EveCharacter

    character_ids = [m.character_id for m in members if m.character_id]
    return dict(
        EveCharacter.objects.filter(
            character_id__in=character_ids,
            user__isnull=False,
        ).values_list("character_id", "user__discord_user__id")
    )


def roles_out(campaign: Campaign, user, manager: bool) -> dict:
    rows = role_service.ensure_roles(campaign)
    members = {}
    every = list(
        CampaignRoleMember.objects.filter(
            role__campaign=campaign
        ).select_related("role__campaign", "user__discord_user")
    )
    for member in every:
        members.setdefault(member.role_id, []).append(member)
    on_server_ids = _cached_server_ids(campaign)
    owner_ids = _owner_discord_ids(every)
    # Characters someone on the site owns, with or without Discord linked.
    owned = set(owner_ids)

    mails = invite_mail.states(every)

    def mail(member) -> MailState:
        return mails.get(member.id, MailState())

    def discord_id(member) -> int | None:
        linked = getattr(getattr(member.user, "discord_user", None), "id", 0)
        return (
            member.discord_user_id
            or linked
            or owner_ids.get(member.character_id)
        )

    def on_server(member) -> bool:
        return (
            member.source == CampaignRoleMember.Source.DISCORD
            or discord_id(member) in on_server_ids
        )

    return {
        "roles": [
            {
                "kind": role.kind,
                "label": LABELS[role.kind],
                "discord_role_id": _id(role.discord_role_id),
                "discord_role_name": role.discord_role_name,
                "synced_at": role.synced_at,
                "sync_error": role.sync_error,
                "reads": sorted(role_service.READS[role.kind]),
                "edits": sorted(role_service.EDITS[role.kind]),
                "members": [
                    {
                        "id": member.id,
                        "source": member.source,
                        "discord_user_id": _id(member.discord_user_id),
                        "discord_name": member.discord_name,
                        "character_id": member.character_id,
                        "character_name": member.character_name,
                        "corporation_name": member.corporation_name,
                        "alliance_name": member.alliance_name,
                        "signed_in": member.user_id is not None,
                        "on_server": on_server(member),
                        "can_invite": member.user_id is not None
                        or member.character_id in owned,
                        "invited_at": member.invited_at,
                        "can_mail": member.user_id is None
                        and member.character_id is not None
                        and member.character_id not in owned,
                        "mail_sending": mail(member).sending,
                        "mailed_at": mail(member).mailed_at,
                        "mail_error": mail(member).error,
                        "grant_error": member.grant_error,
                    }
                    for member in members.get(role.id, [])
                ],
            }
            for role in rows
        ],
        "can_change": _can_edit(user, campaign, "roles"),
        "can_map": manager,
        "discord_roles": (
            role_service.discord_roles(campaign) if manager else []
        ),
    }


ROLES_RESPONSE = {
    200: schemas.CampaignRolesOut,
    400: ErrorResponse,
    403: ErrorResponse,
    404: None,
}
