"""Read endpoints. Everything a campaign page renders comes from here."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Q
from django.http import Http404
from django.utils import timezone

from app.errors import ErrorResponse
from authentication import AuthBearer, AuthOptional
from campaigns.endpoints.base import router
from campaigns.endpoints import overlay, schemas, serializers
from campaigns.helpers import campaign_day, campaign_week, week_bounds
from campaigns.models import (
    ADVANTAGE_SITE_KINDS,
    Campaign,
    CampaignAdvantageReading,
    CampaignAward,
    CampaignEvent,
    CampaignKillmail,
    CampaignSiteCompletion,
    CampaignStatus,
    CampaignStructure,
    CampaignWeekTarget,
    KillmailOutcome,
    SiteKind,
)
from campaigns.services import disclosure
from campaigns.services import roles as role_service
from campaigns.services import entities as entity_service
from campaigns.services import fleets as fleet_service
from campaigns.services import objectives, plan, stats
from campaigns.services.tickers import alliance_tickers, owner_alliance
from eveonline.models import EveCharacter
from fleets.helpers.fleet_boss import in_game_fleet_commander
from fleets.helpers.private_visibility import private_hidden_q
from fleets.helpers.visibility import limited_to_own_groups, visible_fleets_q
from fleets.models import EveFleet, EveFleetInstance, EveFleetInstanceMember
from groups.helpers.feature_access import require_feature

VIEW_FEATURE = "campaigns.view"
MAX_LIMIT = 200
HOSTILE_GANG_WINDOW_HOURS = 2


def _visible(request):
    """Campaigns a viewer may see. Drafts are for staff and the campaign's
    own coordinators."""
    user = request.user
    if getattr(user, "is_authenticated", False) and (
        user.is_staff or user.is_superuser
    ):
        return Campaign.objects.all().prefetch_related("systems")
    queryset = Campaign.objects.exclude(status=CampaignStatus.DRAFT)
    coordinated = disclosure.coordinated_ids(user)
    if coordinated:
        queryset = Campaign.objects.filter(
            ~Q(status=CampaignStatus.DRAFT) | Q(id__in=coordinated)
        )
    return queryset.prefetch_related("systems")


def _get(request, slug: str) -> Campaign:
    """The campaign at ``slug``: its slug, or its public key."""
    return disclosure.resolve(_visible(request), slug, request.user)


def _require_view(user, campaign: Campaign):
    """The campaigns feature, or a place on this campaign's Ally side."""
    denied = require_feature(user, VIEW_FEATURE)
    if denied and disclosure.is_ally(user, campaign):
        return None
    return denied


def _may_read(request, campaign: Campaign, scope: str = ""):
    """Gate every read on the campaign's own visibility.

    A campaign's sub-resources are as sensitive as the campaign itself: the
    roster names pilots, the coverage chart shows the hours the alliance is
    not online, and the strip says which gang is forming right now. Only a
    campaign explicitly marked public is readable without the feature.

    An undisclosed campaign's sub-resources are for its managers and its
    coordinators. A coordinator reads only the parts the managers shared
    with them (``scope``), feature or not.
    """
    viewer = disclosure.role(request.user, campaign)
    if viewer == disclosure.COORDINATOR:
        if scope and disclosure.user_may(request.user, campaign, scope):
            return None
        if campaign.undisclosed:
            return 403, {"detail": "not_shared_with_coordinators"}
    elif viewer == disclosure.MEMBER and campaign.undisclosed:
        raise Http404
    if campaign.visibility == "public":
        return None
    return _require_view(request.user, campaign)


def _may_read_public(request, campaign: Campaign):
    """The Overview and Battles tabs: anyone may read a disclosed campaign's
    war score and battles, signed out included. On an undisclosed campaign
    every coordinator and role holder reads them too: they are the base
    every viewer of the campaign gets, whatever their role shares. Everyone
    else keeps every rule of ``_may_read``."""
    if not campaign.undisclosed:
        return None
    if disclosure.role(request.user, campaign) == disclosure.COORDINATOR:
        return None
    return _may_read(request, campaign)


def _content_curator(user, campaign: Campaign) -> bool:
    """Managers and the campaigns.content feature curate the news."""
    # pylint: disable-next=import-outside-toplevel
    from campaigns.endpoints.content_helpers import can_manage_content

    return bool(user) and can_manage_content(user, campaign)


def _editable(user, campaign: Campaign, viewer: str) -> list[str]:
    """What this viewer may change: everything for managers, else what
    their campaign roles own."""
    if viewer == disclosure.MANAGER:
        return sorted(
            {area for areas in role_service.EDITS.values() for area in areas}
        )
    found: set[str] = set()
    for kind in role_service.kinds_for(user, campaign):
        found |= role_service.EDITS.get(kind, set())
    # Coordinators invited before roles link their own Discord server.
    if disclosure.invited(user, campaign):
        found.add("discord")
    return sorted(found)


def _clamp(limit: int) -> int:
    """A page size the database can actually serve."""
    return max(1, min(limit, MAX_LIMIT))


@router.get(
    "",
    response={200: list[schemas.CampaignListItem], 403: ErrorResponse},
    auth=AuthOptional(),
)
def list_campaigns(request, status: str = ""):
    """Live campaigns first, then upcoming, then finished.

    A viewer without the feature still sees campaigns marked public, the
    ones they coordinate, and the disclosed ones they are an ally on.
    """
    permitted = require_feature(request.user, VIEW_FEATURE) is None
    queryset = _visible(request)
    if not permitted:
        queryset = queryset.filter(
            Q(visibility="public")
            | Q(id__in=disclosure.coordinated_ids(request.user))
            | Q(id__in=disclosure.allied_ids(request.user))
        )
        if not queryset.exists():
            return require_feature(request.user, VIEW_FEATURE)
    if status:
        queryset = queryset.filter(status=status)

    order = {
        CampaignStatus.ACTIVE: 0,
        CampaignStatus.PAUSED: 0,
        CampaignStatus.SCHEDULED: 1,
        CampaignStatus.COMPLETED: 2,
        CampaignStatus.ARCHIVED: 3,
        CampaignStatus.DRAFT: 4,
    }
    campaigns = sorted(
        queryset,
        key=lambda c: (order.get(c.status, 9), -c.start_at.timestamp()),
    )
    user = (
        request.user
        if getattr(request.user, "is_authenticated", False)
        else None
    )
    return [
        (
            serializers.list_item(campaign, user)
            if disclosure.sees_details(user, campaign)
            else serializers.redacted_list_item(campaign, user)
        )
        for campaign in campaigns
    ]


@router.get(
    "/entities",
    response={
        200: list[schemas.UniverseEntityMatch],
        400: ErrorResponse,
        403: ErrorResponse,
    },
    auth=AuthBearer(),
)
def search_entities(request, kind: str, q: str = ""):
    """Autocomplete corporations and alliances for structure scouting, and
    characters for campaign roles. Campaign members only: it searches the
    pilots on the site. Campaign coordinators (who may belong to an ally) may
    search too."""
    denied = require_feature(request.user, VIEW_FEATURE)
    if denied and not disclosure.coordinated_ids(request.user):
        return denied
    if kind not in entity_service.KINDS:
        return 400, {
            "detail": "kind must be corporation, alliance or character"
        }
    return entity_service.search_entities(request.user, kind, q)


@router.get(
    "/overlay",
    response={200: schemas.CampaignOverlay, 403: ErrorResponse},
    auth=AuthBearer(),
)
def get_overlay(request):
    """The desktop app's Campaigns window: the pilot's live campaign.

    Declared above ``/{slug}`` so it is not read as a slug. It names pilots,
    so it needs the feature even when the campaign itself is public.
    """
    denied = require_feature(request.user, VIEW_FEATURE)
    if denied:
        return denied
    campaign = overlay.pick_campaign(request.user)
    return {
        "campaign": overlay.overlay(campaign) if campaign else None,
        "campaigns": overlay.campaigns(request.user),
    }


@router.get(
    "/{slug}",
    response={200: schemas.CampaignDetail, 403: ErrorResponse, 404: None},
    auth=AuthOptional(),
)
def get_campaign(request, slug: str):
    campaign = _get(request, slug)
    user = (
        request.user
        if getattr(request.user, "is_authenticated", False)
        else None
    )
    viewer = disclosure.role(user, campaign)
    if campaign.undisclosed and viewer == disclosure.MEMBER:
        denied = _require_view(request.user, campaign)
        if denied:
            return denied
        return serializers.redacted_detail(campaign, user)
    # A role holder who reads none of the plan (IT, an invited coordinator
    # nothing was shared with) gets what any other viewer would.
    scoped = viewer == disclosure.COORDINATOR and bool(
        disclosure.scopes(user, campaign)
    )
    if not scoped:
        if _may_read(request, campaign):
            # Anyone may open a disclosed campaign; without the feature
            # they get its Overview (briefing, dates, sides), not the
            # alliance's plans.
            detail = serializers.public_detail(campaign, user)
            if viewer == disclosure.COORDINATOR:
                detail.update(
                    {
                        "viewer_role": viewer,
                        "undisclosed": campaign.undisclosed,
                        "coordinator_scopes": [],
                        "viewer_roles": sorted(
                            role_service.kinds_for(user, campaign)
                        ),
                        "can_edit": _editable(user, campaign, viewer),
                    }
                )
            return detail

    enlistment = (
        campaign.enlistments.filter(user=user, status="active").first()
        if user
        else None
    )

    parties = list(campaign.parties.all())
    structures = list(
        campaign.structures.select_related("timer", "killmail").all()
    )
    tickers = alliance_tickers(
        (owner_alliance(row)[0] for row in structures), campaign
    )
    shared = (
        disclosure.scopes(user, campaign)
        if viewer == disclosure.COORDINATOR
        else {"sides", "structures", "fittings"}
    )
    return {
        "id": campaign.id,
        "slug": campaign.slug,
        "name": campaign.name,
        "undisclosed": campaign.undisclosed,
        "redacted": False,
        "viewer_role": viewer,
        "coordinator_scopes": (
            sorted(shared) if viewer == disclosure.COORDINATOR else []
        ),
        "viewer_roles": sorted(role_service.kinds_for(user, campaign)),
        # Only when the ally side is what opens it: an alliance member whose
        # corporation is also listed as an ally is still a member.
        "viewer_ally": (
            disclosure.is_ally(user, campaign)
            and require_feature(user, VIEW_FEATURE) is not None
        ),
        "pinned_post_id": campaign.pinned_post_id,
        "can_manage_content": _content_curator(user, campaign),
        "can_edit": _editable(user, campaign, viewer),
        "can_add_timer": disclosure.may_add_timer(user, campaign),
        "coordination_ready": viewer == disclosure.MANAGER
        and bool(
            campaign.coordination_timers_channel_id
            or campaign.coordination_fleets_channel_id
        ),
        "short_code": campaign.short_code,
        "tagline": campaign.tagline,
        "description_md": campaign.description_md,
        "phases": serializers.timeline_out(campaign),
        "notice_title": campaign.notice_title,
        "notice_md": campaign.notice_md,
        "cover_image_url": campaign.cover_image_url,
        "kind": campaign.kind,
        "status": campaign.status,
        "start_at": campaign.start_at,
        "end_at": campaign.end_at,
        "commander_order_text": disclosure.commander_order(campaign, user),
        "commander_order_is_draft": campaign.commander_order_is_draft,
        "systems": serializers.campaign_systems(campaign),
        "areas": serializers.campaign_areas(campaign),
        "parties": (
            [serializers.party_out(row) for row in parties]
            if "sides" in shared
            else []
        ),
        "structures": (
            [
                serializers.structure_out(
                    row, parties=parties, tickers=tickers
                )
                for row in structures
            ]
            if "structures" in shared
            else []
        ),
        "fittings": (
            serializers.campaign_fittings(campaign)
            if "fittings" in shared
            else []
        ),
        "totals": stats.campaign_totals(campaign),
        "is_enlisted": enlistment is not None,
        "characters_included": (
            enlistment.characters.filter(included_until__isnull=True).count()
            if enlistment
            else 0
        ),
        "characters_tracked": (
            serializers.tracked_character_counts([user.id]).get(user.id, 0)
            if enlistment
            else 0
        ),
        "standing_fleet_up": False,
        "standing_fleet_members": 0,
        "standing_fleet_boss": None,
        "features": campaign.features,
        "paused_at": campaign.paused_at,
    }


@router.get(
    "/{slug}/now",
    response={200: schemas.RightNow, 403: ErrorResponse, 404: None},
    auth=AuthOptional(),
)
def get_right_now(request, slug: str):
    """Why undock in the next ten minutes."""
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied
    user = (
        request.user
        if getattr(request.user, "is_authenticated", False)
        else None
    )

    # "Right now" means right now: an event the feed still calls active but
    # that started hours ago is history, not a reason to undock.
    live_since = timezone.now() - timedelta(hours=HOSTILE_GANG_WINDOW_HOURS)
    hostile = (
        CampaignEvent.objects.filter(
            campaign=campaign,
            kind=CampaignEvent.Kind.HOSTILE_GANG,
            is_active=True,
            occurred_at__gte=live_since,
        )
        .select_related("campaign_system")
        .order_by("-occurred_at")[:3]
    )

    # A gang is only worth joining while it is still forming up.
    forming_since = timezone.now() - timedelta(hours=2)
    forming = (
        CampaignEvent.objects.filter(
            campaign=campaign,
            kind=CampaignEvent.Kind.GANG_FORMED,
            is_active=True,
            occurred_at__gte=forming_since,
        )
        .select_related("campaign_system")
        .order_by("-occurred_at")[:5]
    )

    orders = plan.orders_for(campaign, user) if user else []
    starters = stats.primary_characters(
        [event.user_id for event in forming if event.user_id]
    )

    ticker = [
        {
            "killmail_id": mail.killmail_id,
            "outcome": mail.outcome,
            "isk_value": mail.isk_value,
            "killmail_time": mail.killmail_time.isoformat(),
        }
        for mail in CampaignKillmail.objects.filter(campaign=campaign)[:8]
    ]

    return {
        "active_pilots": stats.active_recently(campaign),
        "system_heat": stats.system_heat(campaign),
        "hostile_gangs": [
            {
                "title": event.title,
                "system": (
                    event.campaign_system.name if event.campaign_system else ""
                ),
                "occurred_at": event.occurred_at.isoformat(),
            }
            for event in hostile
        ],
        "standing_fleet_up": False,
        "standing_fleet_members": 0,
        "standing_fleet_boss": None,
        "gangs_forming": [
            {
                "id": event.id,
                "ships": (event.payload or {}).get("ships", ""),
                "note": event.body,
                "system": (
                    event.campaign_system.name
                    if event.campaign_system
                    else None
                ),
                "started_by": (
                    starters.get(event.user_id, (None, stats.UNKNOWN_PILOT))[1]
                    if event.user_id
                    else ""
                ),
                "occurred_at": event.occurred_at.isoformat(),
            }
            for event in forming
        ],
        "my_orders_done": sum(1 for order in orders if order["completed"]),
        "my_orders_total": len(orders),
        "ticker": ticker,
    }


@router.get(
    "/{slug}/week",
    response={200: schemas.WeekPlan, 403: ErrorResponse, 404: None},
    auth=AuthOptional(),
)
def get_week(request, slug: str):
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied
    # A finished campaign reports its last week, not the calendar's.
    week_start = campaign_week(campaign)
    user = (
        request.user
        if getattr(request.user, "is_authenticated", False)
        else None
    )
    window = week_bounds(week_start)

    targets = []
    for row in CampaignWeekTarget.objects.filter(
        campaign_system__campaign=campaign, week_start=week_start
    ).select_related("campaign_system"):
        mine = _my_contribution(row.campaign_system, user, window)
        targets.append(
            {
                "id": row.id,
                "system": row.campaign_system.name,
                "system_id": row.campaign_system_id,
                "goal": row.campaign_system.goal,
                "metric": row.metric,
                "target": row.target,
                "progress": row.progress,
                "pace_expected": row.pace_expected,
                "baseline": row.baseline,
                "pace": row.pace,
                "proposed": row.proposed,
                "last_week_actual": row.last_week_actual,
                "days_under_line": row.days_under_line,
                "projected_arc_date": row.projected_arc_date,
                **mine,
            }
        )

    return {
        **plan.week_position(campaign, week_start),
        "targets": targets,
        "progress": plan.week_system_progress(campaign, week_start),
        "objective_rows": objectives.weekly_rows(campaign),
        "commander_order_text": disclosure.commander_order(campaign, user),
        "summary": stats.week_summary(campaign),
    }


def _my_contribution(campaign_system, user, window) -> dict:
    """What the viewer did towards one system this week."""
    empty = {
        "my_complexes": 0,
        "my_advantage_sites": 0,
        "my_readings": 0,
        "my_structures_reported": 0,
    }
    if user is None:
        return empty
    start, end = window
    sites = CampaignSiteCompletion.objects.filter(
        campaign_system=campaign_system,
        user=user,
        occurred_at__gte=start,
        occurred_at__lt=end,
        scored=True,
    )
    return {
        "my_complexes": sites.filter(site_kind=SiteKind.COMPLEX).count(),
        "my_advantage_sites": sites.filter(
            site_kind__in=ADVANTAGE_SITE_KINDS
        ).count(),
        "my_readings": CampaignAdvantageReading.objects.filter(
            campaign_system=campaign_system,
            reported_by=user,
            reported_at__gte=start,
            reported_at__lt=end,
            status="accepted",
        ).count(),
        "my_structures_reported": CampaignStructure.objects.filter(
            campaign=campaign_system.campaign,
            solar_system_id=campaign_system.solar_system_id,
            created_by=user,
            created_at__gte=start,
            created_at__lt=end,
        ).count(),
    }


@router.get(
    "/{slug}/fleets",
    response={
        200: list[schemas.CampaignFleetOut],
        403: ErrorResponse,
        404: None,
    },
    auth=AuthOptional(),
)
def get_fleets(request, slug: str, limit: int = 50):
    """Every fleet attributed to the campaign, newest first, with its impact."""
    campaign = _get(request, slug)
    denied = _may_read(request, campaign, scope="fleets")
    if denied:
        return denied

    shown = campaign.fleets.select_related("created_by", "doctrine")
    # Never a private fleet the viewer was not invited to. Associates and
    # anonymous viewers also never see another group's members-only fleet.
    visible = EveFleet.objects.filter(visible_fleets_q(request.user)).values(
        "pk"
    )
    if (
        limited_to_own_groups(request.user)
        or not request.user.is_authenticated
    ):
        shown = shown.filter(pk__in=visible)
    else:
        shown = shown.filter(~private_hidden_q() | Q(pk__in=visible))
    fleets = list(shown.order_by("-start_time")[: _clamp(limit)])
    if not fleets:
        return []
    fleet_ids = [fleet.id for fleet in fleets]

    live_ids = set(
        EveFleetInstance.objects.filter(
            eve_fleet_id__in=fleet_ids, end_time__isnull=True
        ).values_list("eve_fleet_id", flat=True)
    )
    pilots: dict[int, set] = {}
    for fleet_id, character_id in EveFleetInstanceMember.objects.filter(
        eve_fleet_instance__eve_fleet_id__in=fleet_ids
    ).values_list("eve_fleet_instance__eve_fleet_id", "character_id"):
        pilots.setdefault(fleet_id, set()).add(character_id)

    impact: dict[int, dict] = {}
    for fleet_id, outcome, isk in CampaignKillmail.objects.filter(
        campaign=campaign, fleet_id__in=fleet_ids
    ).values_list("fleet_id", "outcome", "isk_value"):
        row = impact.setdefault(
            fleet_id, {"kills": 0, "losses": 0, "isk_destroyed": 0}
        )
        if outcome == KillmailOutcome.KILL:
            row["kills"] += 1
            row["isk_destroyed"] += isk
        elif outcome == KillmailOutcome.LOSS:
            row["losses"] += 1

    return [
        {
            "id": fleet.id,
            "type": fleet.type,
            "description": _fleet_description(fleet),
            "objective": fleet.objective or "",
            "start_time": fleet.start_time,
            "status": fleet.status,
            **_commander(fleet),
            "doctrine": fleet.doctrine.name if fleet.doctrine else None,
            "aar_link": fleet.aar_link or None,
            "is_live": fleet.id in live_ids,
            "pilots": len(pilots.get(fleet.id, ())),
            **impact.get(
                fleet.id, {"kills": 0, "losses": 0, "isk_destroyed": 0}
            ),
        }
        for fleet in fleets
    ]


def _fleet_description(fleet) -> str:
    """Drop the local ``[prod#…]`` import marker from the visible copy."""
    text = fleet.description or ""
    if text.startswith("[prod#"):
        close = text.find("]")
        if close != -1:
            return text[close + 1 :].lstrip()
    return text


def _commander(fleet) -> dict:
    """The FC as the public sees them: the character that ran the fleet in
    game, never the main behind an alt (docs/fleets/fleet-on-alt.md)."""
    character = in_game_fleet_commander(fleet)
    if character:
        name = character.character_name
    elif fleet.created_by_id:
        name = stats.pilot_name(fleet.created_by_id)
    else:
        name = None
    return {
        "fleet_commander": name,
        "fleet_commander_id": character.character_id if character else None,
    }


@router.get(
    "/{slug}/orders",
    response={200: list[schemas.OrderOut], 403: ErrorResponse, 404: None},
    auth=AuthOptional(),
)
def get_orders(request, slug: str):
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied
    user = (
        request.user
        if getattr(request.user, "is_authenticated", False)
        else None
    )
    return plan.orders_for(campaign, user)


@router.get(
    "/{slug}/systems",
    response={
        200: list[schemas.CampaignSystemSummary],
        403: ErrorResponse,
        404: None,
    },
    auth=AuthOptional(),
)
def get_systems(request, slug: str):
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied
    return serializers.campaign_systems(campaign)


@router.get(
    "/{slug}/leaderboard",
    response={
        200: list[schemas.LeaderboardRow],
        403: ErrorResponse,
        404: None,
    },
    auth=AuthOptional(),
)
def get_leaderboard(
    request,
    slug: str,
    metric: str = "kills",
    period: str = "week",
    limit: int = 25,
):
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied
    return stats.leaderboard(
        campaign, metric=metric, period=period, limit=_clamp(limit)
    )


@router.get(
    "/{slug}/leaderboard/corporations",
    response={
        200: list[schemas.CorporationLeaderboardRow],
        403: ErrorResponse,
        404: None,
    },
    auth=AuthOptional(),
)
def get_corporation_leaderboard(
    request,
    slug: str,
    metric: str = "kills",
    period: str = "week",
    limit: int = 25,
):
    """The pilot leaderboard summed by each pilot's main's corporation."""
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied
    return stats.corporation_leaderboard(
        campaign, metric=metric, period=period, limit=_clamp(limit)
    )


@router.get(
    "/{slug}/killmails",
    response={200: list[schemas.KillmailOut], 403: ErrorResponse, 404: None},
    auth=AuthOptional(),
)
def get_killmails(
    request, slug: str, outcome: str = "", limit: int = 50, offset: int = 0
):
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied
    queryset = CampaignKillmail.objects.filter(campaign=campaign).exclude(
        outcome="unscored"
    )
    if outcome:
        queryset = queryset.filter(outcome=outcome)
    start = max(0, offset)
    return [
        serializers.killmail_out(mail)
        for mail in queryset[start : start + _clamp(limit)]
    ]


@router.get(
    "/{slug}/sites",
    response={200: list[schemas.SiteOut], 403: ErrorResponse, 404: None},
    auth=AuthOptional(),
)
def get_sites(request, slug: str, limit: int = 50, offset: int = 0):
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied

    start = max(0, offset)
    rows = list(
        CampaignSiteCompletion.objects.filter(
            campaign=campaign
        ).select_related("campaign_system", "complex")[
            start : start + _clamp(limit)
        ]
    )
    names = dict(
        EveCharacter.objects.filter(
            character_id__in=[
                row.character_id for row in rows if row.character_id
            ]
        ).values_list("character_id", "character_name")
    )
    return [
        {
            "id": row.id,
            "occurred_at": row.occurred_at,
            "site_kind": row.site_kind,
            "amount_lp": row.amount_lp,
            "system": row.campaign_system.name,
            "character_id": row.character_id,
            "character_name": names.get(row.character_id, ""),
            "plex_class": (
                row.complex.inferred_plex_class if row.complex else ""
            ),
            "plex_size": (
                serializers.complex_size(row.complex.class_candidates)
                if row.complex
                else ""
            ),
            "confidence": row.complex.confidence if row.complex else "",
        }
        for row in rows
    ]


@router.get(
    "/{slug}/timeline",
    response={200: list[schemas.TimelineEvent], 403: ErrorResponse, 404: None},
    auth=AuthOptional(),
)
def get_timeline(request, slug: str, limit: int = 50):
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied

    rows = CampaignEvent.objects.filter(campaign=campaign).select_related(
        "campaign_system"
    )[: _clamp(limit)]
    return [
        {
            "id": event.id,
            "kind": event.kind,
            "occurred_at": event.occurred_at,
            "title": event.title,
            "body": event.body,
            "side": event.side,
            "source": event.source,
            "system": (
                event.campaign_system.name if event.campaign_system else None
            ),
            "is_active": event.is_active,
        }
        for event in rows
    ]


@router.get(
    "/{slug}/awards",
    response={200: list[schemas.AwardOut], 403: ErrorResponse, 404: None},
    auth=AuthOptional(),
)
def get_awards(request, slug: str, limit: int = 50):
    """Weekly winners newest first, then the campaign awards."""
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied

    rows = list(
        CampaignAward.objects.filter(campaign=campaign)[: _clamp(limit)]
    )
    winners = stats.primary_characters([award.user_id for award in rows])
    return [
        {
            "code": award.code,
            "label": award.label,
            "scope": award.scope,
            "week_start": award.week_start,
            "awarded_at": award.awarded_at,
            "character_id": winners.get(award.user_id, (None, ""))[0],
            "character_name": winners.get(award.user_id, (None, ""))[1],
            "value": (award.payload or {}).get("value"),
            "metric": (award.payload or {}).get("metric", ""),
        }
        for award in rows
    ]


@router.get(
    "/{slug}/roster",
    response={200: schemas.Roster, 403: ErrorResponse, 404: None},
    auth=AuthOptional(),
)
def get_roster(request, slug: str):
    """Who is in, when they play, and where the coverage hole is."""
    campaign = _get(request, slug)
    denied = _may_read(request, campaign)
    if denied:
        return denied

    rows = serializers.roster_rows(campaign)

    return {
        "pilots": rows,
        "corporations": serializers.roster_corporations(
            rows,
            campaign_day(),
            mails_by_user=stats.kill_mails_by_user(campaign),
            fleets_by_user=fleet_service.fleet_ids_by_user(campaign),
        ),
        "coverage": serializers.coverage_by_hour(campaign),
        "by_timezone": serializers.roster_timezones(rows),
    }
