"""Endpoints a pilot uses: enlist, ready their characters, report, form up."""

from __future__ import annotations

import logging

from django.shortcuts import get_object_or_404
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer
from campaigns.endpoints.base import router
from campaigns.endpoints import schemas
from campaigns.models import (
    Campaign,
    CampaignEnlistment,
    CampaignEnlistmentCharacter,
    CampaignEnlistmentPeriod,
    CampaignEvent,
    CampaignStatus,
    CampaignSystem,
)
from campaigns.services import advantage, disclosure, stats
from esi_health.models import ScopeRollout
from esi_health.services import token_scopes
from eveonline.endpoints.characters._helpers import outdated_scope_labels
from eveonline.models import EveCharacter, EveCorporation, EvePlayer
from eveonline.scopes import CAMPAIGN_SCOPES
from groups.helpers.feature_access import require_feature

logger = logging.getLogger(__name__)


ENLIST_FEATURE = "campaigns.enlist"
GANG_FEATURE = "campaigns.form_gang"

DEFAULT_REDIRECT = "/account/campaigns/"

TOKEN_CHAIN_URL = (
    "/api/eveonline/characters/add"
    "?token_type=FactionWarfare&character_id={character_id}&redirect_url={redirect}"
)

# The account page's refresh: log in again at the token's own level.
REFRESH_URL = (
    "/api/eveonline/characters/add"
    "?character_id={character_id}&redirect_url={redirect}"
)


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


def _enlisted(user, campaign: Campaign) -> bool:
    return CampaignEnlistment.objects.filter(
        campaign=campaign, user=user, status="active"
    ).exists()


def _may_act(request, campaign: Campaign, feature: str):
    """Holding the feature is not enough; you have to be in this campaign.

    Otherwise anyone in the alliance could take another campaign's standing
    fleet, or feed its advantage consensus without flying in it.
    """
    denied = require_feature(request.user, feature)
    if denied:
        return denied
    if campaign.status not in WRITABLE_STATUSES:
        return 409, {"detail": f"campaign is {campaign.status}"}
    if not _enlisted(request.user, campaign):
        return 403, {"detail": "not_enlisted"}
    return None


def _safe_redirect(redirect_url: str) -> str:
    """Only ever hand our own paths to the SSO round trip."""
    if redirect_url.startswith("/") and not redirect_url.startswith("//"):
        return redirect_url
    return DEFAULT_REDIRECT


def _has_campaign_scopes(
    character: EveCharacter, scopes: set[str] | None = None
) -> bool:
    """Sites and advantage need the notification scope. Kills come from the feed.

    The Faction Warfare token type carries that scope, but readiness must
    not demand every scope in it. Structure search was added to Basic later,
    and requiring it sent pilots who already had notifications through Discord
    and EVE only to land on the same Missing scopes row.
    """
    token = character.token
    if token is None:
        return False
    required = set(CAMPAIGN_SCOPES)
    if scopes is None:
        scopes = set(
            token.scopes.filter(name__in=required).values_list(
                "name", flat=True
            )
        )
    return required.issubset(scopes)


def _character_state(
    character: EveCharacter, scopes: set[str] | None = None
) -> tuple[str, str]:
    """One word for what this character is ready for."""
    if character.esi_deleted:
        return "removed", "nothing"
    if character.esi_suspended or character.token is None:
        return "lapsed", "nothing"
    if _has_campaign_scopes(character, scopes):
        return "ready", "kills, losses, sites and advantage"
    return "needs_update", "kills and losses"


@router.get(
    "/readiness",
    response={200: schemas.ReadinessOut, 403: ErrorResponse},
    auth=AuthBearer(),
)
def get_readiness(request, redirect_url: str = DEFAULT_REDIRECT):
    """Every character on one row, with the one action each of them needs."""
    denied = require_feature(request.user, ENLIST_FEATURE)
    if denied:
        return denied

    redirect_url = _safe_redirect(redirect_url)
    characters = EveCharacter.objects.filter(
        user=request.user, esi_deleted=False
    ).select_related("token")

    player = EvePlayer.objects.filter(user=request.user).first()
    primary_id = (
        player.primary_character.character_id
        if player and player.primary_character
        else None
    )

    included_ids = set(
        CampaignEnlistmentCharacter.objects.filter(
            enlistment__user=request.user, included_until__isnull=True
        ).values_list("character__character_id", flat=True)
    )
    # Before enlisting nobody is included or excluded yet, and every
    # character would count on the first enlist.
    enlisted_anywhere = CampaignEnlistmentCharacter.objects.filter(
        enlistment__user=request.user
    ).exists()

    scopes_by_token = token_scopes(
        character.token_id for character in characters
    )
    rollouts = list(ScopeRollout.objects.all())
    corporation_names = dict(
        EveCorporation.objects.filter(
            corporation_id__in={
                character.corporation_id
                for character in characters
                if character.corporation_id
            }
        ).values_list("corporation_id", "name")
    )

    rows = []
    tracked = 0
    for character in characters:
        scopes = scopes_by_token.get(character.token_id, set())
        state, counts_for = _character_state(character, scopes)
        if state == "ready":
            tracked += 1
        refresh_labels = outdated_scope_labels(character, scopes, rollouts)
        rows.append(
            {
                "character_id": character.character_id,
                "character_name": character.character_name,
                "corporation_id": character.corporation_id,
                "corporation_name": corporation_names.get(
                    character.corporation_id, ""
                ),
                "is_primary": character.character_id == primary_id,
                "token_type": character.esi_token_level or "",
                "counts_for": counts_for,
                "state": state,
                "included": (
                    character.character_id in included_ids
                    or not enlisted_anywhere
                ),
                "action_url": (
                    TOKEN_CHAIN_URL.format(
                        character_id=character.character_id,
                        redirect=redirect_url,
                    )
                    if state != "ready"
                    else ""
                ),
                "refresh_labels": refresh_labels,
                "refresh_url": (
                    REFRESH_URL.format(
                        character_id=character.character_id,
                        redirect=redirect_url,
                    )
                    if refresh_labels
                    else ""
                ),
            }
        )

    rows.sort(key=lambda row: (not row["is_primary"], row["character_name"]))
    return {"characters": rows, "tracked": tracked, "total": len(rows)}


@router.post(
    "/{slug}/enlist",
    response={200: schemas.EnlistResponse, 403: ErrorResponse},
    auth=AuthBearer(),
)
def enlist(request, slug: str, payload: schemas.EnlistRequest):
    """Enlist, and include every character that is not already excluded."""
    denied = require_feature(request.user, ENLIST_FEATURE)
    if denied:
        return denied

    campaign = _campaign(request, slug)
    enlistment, _ = CampaignEnlistment.objects.update_or_create(
        campaign=campaign,
        user=request.user,
        defaults={
            "status": "active",
            "source": payload.source,
            "digest_hour": payload.digest_hour,
        },
    )

    open_period = enlistment.periods.filter(left_at__isnull=True).first()
    if not open_period:
        CampaignEnlistmentPeriod.objects.create(enlistment=enlistment)

    characters = EveCharacter.objects.filter(
        user=request.user, esi_deleted=False
    ).select_related("token")

    missing = []
    included = 0
    for character in characters:
        # A character can have several inclusion periods, so we look for an
        # open one rather than assuming a single row per character. A closed
        # period means the pilot deliberately parked that alt, and re-enlisting
        # must not quietly undo that.
        periods = CampaignEnlistmentCharacter.objects.filter(
            enlistment=enlistment, character=character
        )
        if periods.filter(included_until__isnull=True).exists():
            included += 1
        elif not periods.exists():
            CampaignEnlistmentCharacter.objects.create(
                enlistment=enlistment,
                character=character,
                included_from=timezone.now(),
            )
            included += 1
        else:
            continue
        state, _ = _character_state(character)
        if state != "ready":
            missing.append(character.character_name)

    primary = characters.first()
    chain_url = (
        TOKEN_CHAIN_URL.format(
            character_id=primary.character_id,
            redirect=f"/campaigns/{disclosure.address(campaign, request.user)}/",
        )
        if primary and missing
        else ""
    )

    logger.info(
        "%s enlisted in %s via %s", request.user, campaign.slug, payload.source
    )

    return {
        "enlisted": True,
        "characters_included": included,
        "characters_missing_scopes": missing,
        "token_chain_url": chain_url,
    }


@router.delete(
    "/{slug}/enlist",
    response={200: dict, 403: ErrorResponse},
    auth=AuthBearer(),
)
def leave(request, slug: str):
    denied = require_feature(request.user, ENLIST_FEATURE)
    if denied:
        return denied

    campaign = _campaign(request, slug)
    enlistment = CampaignEnlistment.objects.filter(
        campaign=campaign, user=request.user
    ).first()
    if not enlistment:
        return {"enlisted": False}

    enlistment.status = "left"
    enlistment.save(update_fields=["status"])
    enlistment.periods.filter(left_at__isnull=True).update(
        left_at=timezone.now()
    )
    return {"enlisted": False}


@router.put(
    "/{slug}/characters/{character_id}",
    response={200: dict, 403: ErrorResponse},
    auth=AuthBearer(),
)
def include_character(request, slug: str, character_id: int):
    """Count this character from now on."""
    campaign = _campaign(request, slug)
    enlistment = get_object_or_404(
        CampaignEnlistment, campaign=campaign, user=request.user
    )
    character = get_object_or_404(
        EveCharacter, character_id=character_id, user=request.user
    )

    row = CampaignEnlistmentCharacter.objects.filter(
        enlistment=enlistment, character=character, included_until__isnull=True
    ).first()
    if not row:
        CampaignEnlistmentCharacter.objects.create(
            enlistment=enlistment,
            character=character,
            included_from=timezone.now(),
        )
    return {"included": True, "character_id": character_id}


@router.delete(
    "/{slug}/characters/{character_id}",
    response={200: dict, 403: ErrorResponse},
    auth=AuthBearer(),
)
def exclude_character(request, slug: str, character_id: int):
    """Stop counting this character. History already attributed stays."""
    campaign = _campaign(request, slug)
    enlistment = get_object_or_404(
        CampaignEnlistment, campaign=campaign, user=request.user
    )
    CampaignEnlistmentCharacter.objects.filter(
        enlistment=enlistment,
        character__character_id=character_id,
        included_until__isnull=True,
    ).update(included_until=timezone.now())
    return {"included": False, "character_id": character_id}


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
    denied = _may_act(request, campaign, ENLIST_FEATURE)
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
    """Four fields and a line. Anyone enlisted can start one."""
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
