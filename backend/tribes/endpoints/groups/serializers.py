"""Serialize TribeGroup rows for list/detail endpoints."""

from django.db.models import Count
from django.utils import timezone

from groups.helpers.feature_access import (
    can_use_feature,
    tribe_group_effective_affiliation_ids,
)
from groups.models import AffiliationType
from tribes.helpers.structure import can_manage_structure
from tribes.endpoints.groups.rank_serializers import (
    serialize_tribe_group_ranks,
)
from tribes.endpoints.groups.schemas import (
    AffiliationRefSchema,
    QualifyingAssetTypeSchema,
    QualifyingSkillSchema,
    RequirementSchema,
    TribeGroupChiefSeatSchema,
    TribeGroupSchema,
)
from tribes.endpoints.serialization import user_to_character_ref
from tribes.helpers import user_can_manage_group
from tribes.helpers.chief_regions import LABELS as REGION_LABELS, REGIONS
from tribes.helpers.permissions import (
    user_can_view_alliance_rosters,
    user_can_view_group_roster,
)
from tribes.helpers.chiefs import (
    ChiefResolver,
    can_seat_group_chief,
    group_seats,
    user_is_executor,
    volunteer_from,
)
from tribes.helpers.publishing import (
    KIND_EVENT,
    KIND_FLEET,
    KIND_POST,
    can_publish,
    group_role_name,
)
from tribes.models import (
    TribeChiefVolunteer,
    TribeGroup,
    TribeGroupMembership,
)


def _pending_offer(request_user, tg: TribeGroup) -> tuple[int, str] | None:
    """The viewer's pending offer for the group: (id, seat region)."""
    return (
        TribeChiefVolunteer.objects.filter(
            tribe_group=tg,
            user_id=request_user.pk,
            status=TribeChiefVolunteer.STATUS_PENDING,
        )
        .values_list("pk", "region")
        .first()
    )


def _offer_counts(tg: TribeGroup) -> dict[str, int]:
    """Waiting offers per seat region."""
    rows = (
        TribeChiefVolunteer.objects.filter(
            tribe_group=tg, status=TribeChiefVolunteer.STATUS_PENDING
        )
        .values("region")
        .annotate(count=Count("id"))
    )
    return {row["region"]: row["count"] for row in rows}


def viewer_sees_chiefs(
    request_user, tg: TribeGroup, member_group_ids=None
) -> bool:
    """A hidden roster names its chiefs only to signed-in members.

    Anyone who can see alliance rosters, or this group's own roster, sees
    who to ask. Logged-out visitors and other outsiders see an open or
    filled seat but no name. ``member_group_ids``: the viewer's active
    group ids, when the caller already has them."""
    if not tg.roster_hidden:
        return True
    if member_group_ids is not None:
        # The caller already knows the viewer's groups: no membership query.
        return (
            tg.pk in member_group_ids
            or user_can_view_alliance_rosters(request_user)
            or user_can_manage_group(request_user, tg)
        )
    return user_can_view_alliance_rosters(
        request_user
    ) or user_can_view_group_roster(request_user, tg)


def serialize_chief_seats(
    tg: TribeGroup,
    pending_region: str | None = None,
    offer_counts: dict[str, int] | None = None,
    show_chiefs: bool = True,
) -> list[TribeGroupChiefSeatSchema]:
    """Every timezone seat, US, EU, filled or open. ``show_chiefs`` is
    False when a hidden roster's viewer may not see names."""
    by_region = {seat.region: seat for seat in group_seats(tg)}
    offer_counts = offer_counts or {}
    out = []
    for region in REGIONS:
        seat = by_region.get(region)
        out.append(
            TribeGroupChiefSeatSchema(
                region=region,
                label=REGION_LABELS[region],
                # A hidden roster names its chiefs to signed-in members
                # only (viewer_sees_chiefs).
                chief=(
                    user_to_character_ref(seat.user)
                    if seat is not None and show_chiefs
                    else None
                ),
                is_open=seat is None,
                has_volunteered=pending_region == region and seat is None,
                offer_count=offer_counts.get(region, 0) if seat is None else 0,
            )
        )
    return out


def _viewer_chief_flags(request_user, tg: TribeGroup) -> dict:
    """can_seat_chief, and empty volunteer flags filled in when seats are open."""
    return {
        "can_seat_chief": can_seat_group_chief(request_user, tg),
        "can_volunteer_chief": False,
        "chief_volunteer_from": None,
        "chief_offer_id": None,
    }


def _volunteer_flags(request_user, tg: TribeGroup, pending) -> dict:
    """Whether the viewer may volunteer now, else from when (members only)."""
    # The rule may_volunteer applies, with one membership lookup.
    if pending is not None:
        return {}
    if not can_use_feature(request_user, "tribes.apply", tribe_group=tg):
        return {}
    eligible = volunteer_from(request_user, tg)
    if eligible is not None and eligible <= timezone.now():
        return {"can_volunteer_chief": True}
    return {"chief_volunteer_from": eligible.isoformat() if eligible else None}


def effective_allowed_affiliations(
    tribe_group: TribeGroup,
    names: dict[int, str | None] | None = None,
) -> list[AffiliationRefSchema]:
    """``names``: affiliation id -> name (None: no such row), shared across
    a list request so groups that inherit the same feature allowlist look
    it up once."""
    affiliation_ids = tribe_group_effective_affiliation_ids(
        tribe_group,
        feature_code="tribes.apply",
    )
    if not affiliation_ids:
        return []
    if names is None:
        names = {}
    missing = [pk for pk in affiliation_ids if pk not in names]
    if missing:
        names.update(dict.fromkeys(missing))
        names.update(
            AffiliationType.objects.filter(pk__in=missing).values_list(
                "pk", "name"
            )
        )
    rows = sorted(
        (
            (pk, names[pk])
            for pk in affiliation_ids
            if names.get(pk) is not None
        ),
        key=lambda row: (row[1], row[0]),
    )
    return [AffiliationRefSchema(id=pk, name=name) for pk, name in rows]


def _viewer_flags(
    tg: TribeGroup, user, member_group_ids, manages: bool
) -> dict:
    """is_member and the can_* publishing flags for this viewer."""
    if user is None or not getattr(user, "is_authenticated", False):
        return {}
    if member_group_ids is None:
        is_member = TribeGroupMembership.objects.filter(
            user_id=user.pk,
            tribe_group=tg,
            status=TribeGroupMembership.STATUS_ACTIVE,
        ).exists()
    else:
        is_member = tg.pk in member_group_ids

    def allowed(kind):
        return can_publish(
            user, tg, kind, is_member=is_member, manages=manages
        )

    return {
        "is_member": is_member,
        "can_post": allowed(KIND_POST),
        "can_schedule_fleets": allowed(KIND_FLEET),
        "can_create_events": allowed(KIND_EVENT),
    }


# What serialize_requirements reads; prefetch it or pay a query per row.
REQUIREMENT_PREFETCH = (
    "requirements__asset_types__eve_type",
    "requirements__asset_types__locations",
    "requirements__qualifying_skills__eve_type",
)


def serialize_requirements(tg) -> list[RequirementSchema]:
    """The group's qualification requirements, as the API sends them."""
    return [
        RequirementSchema(
            id=req.pk,
            locked=req.locked,
            asset_types=[
                QualifyingAssetTypeSchema(
                    type_id=at.eve_type_id,
                    type_name=at.eve_type.name if at.eve_type else "",
                    # .all() reads the prefetch; values_list() would not.
                    location_ids=[
                        loc.location_id for loc in at.locations.all()
                    ],
                )
                for at in req.asset_types.all()
                if at.eve_type_id
            ],
            qualifying_skills=[
                QualifyingSkillSchema(
                    skill_type_id=s.eve_type_id,
                    skill_name=s.eve_type.name if s.eve_type else "",
                    minimum_level=s.minimum_level,
                )
                for s in req.qualifying_skills.all()
                if s.eve_type_id
            ],
        )
        # Sorted in Python: .order_by() would skip the callers' prefetch.
        for req in sorted(tg.requirements.all(), key=lambda req: req.pk)
    ]


def serialize_tribe_group(
    tg: TribeGroup,
    *,
    request_user=None,
    member_count: int | None = None,
    member_group_ids=None,
    resolver: ChiefResolver | None = None,
    affiliation_names: dict[int, str | None] | None = None,
) -> TribeGroupSchema:
    """``member_group_ids``: the viewer's active group ids, when a list
    endpoint already loaded them. ``affiliation_names``: a dict the list
    endpoint shares across its groups (see effective_allowed_affiliations)."""
    if member_count is None:
        member_count = TribeGroupMembership.objects.filter(
            tribe_group=tg, status=TribeGroupMembership.STATUS_ACTIVE
        ).count()
    resolver = resolver or ChiefResolver()
    acting = resolver.for_group(tg)
    # A hidden roster names its chief to signed-in members only. The
    # interim stand-in (the tribe chief or executor) stays public.
    show_chiefs = viewer_sees_chiefs(request_user, tg, member_group_ids)
    chief_ref = (
        user_to_character_ref(acting.user)
        if acting.user and not acting.is_interim and show_chiefs
        else None
    )
    acting_ref = (
        user_to_character_ref(acting.user)
        if acting.user and (acting.is_interim or show_chiefs)
        else None
    )
    can_apply = False
    can_manage = False
    can_appoint_chief = False
    has_volunteered = False
    pending_region = None
    chief = _viewer_chief_flags(request_user, tg)
    offer_counts = None
    if request_user is not None and getattr(
        request_user, "is_authenticated", False
    ):
        can_apply = can_use_feature(
            request_user, "tribes.apply", tribe_group=tg
        )
        can_manage = user_can_manage_group(request_user, tg)
        # A seat is open while any of its timezones has no chief.
        if len(acting.users) < len(REGIONS) or acting.is_interim:
            can_appoint_chief = user_is_executor(request_user, resolver)
            pending = _pending_offer(request_user, tg)
            pending_region = pending[1] if pending else None
            has_volunteered = pending is not None
            chief["chief_offer_id"] = pending[0] if pending else None
            chief.update(_volunteer_flags(request_user, tg, pending))
            if can_appoint_chief or chief["can_seat_chief"]:
                offer_counts = _offer_counts(tg)

    return TribeGroupSchema(
        id=tg.pk,
        tribe_id=tg.tribe_id,
        tribe_name=tg.tribe.name,
        name=tg.name,
        code=tg.code or "",
        description=tg.description,
        content=tg.content or "",
        discord_channel_id=tg.discord_channel_id,
        chief=chief_ref,
        chiefs=serialize_chief_seats(
            tg, pending_region, offer_counts, show_chiefs=show_chiefs
        ),
        acting_chief=acting_ref,
        chief_is_interim=acting.is_interim,
        can_appoint_chief=can_appoint_chief,
        can_set_chief=can_manage_structure(request_user),
        has_volunteered=has_volunteered,
        **chief,
        is_active=tg.is_active,
        member_count=member_count,
        requirements=serialize_requirements(tg),
        ranks=serialize_tribe_group_ranks(tg),
        required_token_type=tg.required_token_type or None,
        require_off_trial=bool(tg.require_off_trial),
        allowed_affiliations=effective_allowed_affiliations(
            tg, affiliation_names
        ),
        can_apply=can_apply,
        can_manage=can_manage,
        roster_hidden=bool(tg.roster_hidden),
        allow_alliance_posts=bool(tg.allow_alliance_posts),
        allow_open_fleets=bool(tg.allow_open_fleets),
        fleets_enabled=bool(tg.fleets_enabled),
        events_enabled=bool(tg.events_enabled),
        effective_discord_channel_id=(
            str(tg.effective_discord_channel_id)
            if tg.effective_discord_channel_id
            else None
        ),
        discord_role_name=group_role_name(tg),
        **_viewer_flags(tg, request_user, member_group_ids, can_manage),
    )
