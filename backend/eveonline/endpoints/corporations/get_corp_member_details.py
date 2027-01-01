"""GET /corporations/{corporation_id}/members - corporation member details."""

from collections import defaultdict

from django.db.models import Count
from ninja import Router

from alliance.helpers.access import status_rights, trial_promotion_rights
from alliance.models import AllianceHealthSnapshot
from app.errors import ErrorResponse
from authentication import AuthBearer
from dual_citizens.helpers import active_flags
from dual_citizens.leaders import summary as dual_citizen_summary
from esi_health.services import needs_readd
from eveonline.endpoints.corporations.schemas import (
    CorporationMemberAccess,
    CorporationMemberDetails,
)
from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
    can_view_academy_graduation,
    can_promote_corporation_trials,
    can_view_corporation_members,
    can_view_member_characters,
    can_view_member_economics,
)
from eveonline.helpers.corporations.profile import load_corporation
from eveonline.helpers.corporations.stats_cache import corporation_stats
from eveonline.models import EveCharacter, EvePlayer
from exits.helpers.answers import can_answer
from exits.helpers.history import members_with_history
from exits.helpers.joins import can_lead
from groups.helpers import is_self_promotion
from groups.models import UserCommunityStatus, UserCommunityStatusHistory
from timezones.schemas import TimezoneTag
from timezones.services import timezone_tags_for
from tribes.models import TribeGroupMembership

STATUS_HISTORY_LIMIT = 5

router = Router(tags=["Corporations"])


@router.get(
    "corporations/{corporation_id}/members",
    response={
        200: list[CorporationMemberDetails],
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Get corporation member details (leadership only)",
)
def get_corp_member_details(request, corporation_id: int):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    if not can_view_corporation_members(request.user, corporation):
        return 403, ErrorResponse(detail="Not authorised")
    return member_rows(request.user, corporation)


@router.get(
    "corporations/{corporation_id}/members/access",
    response={200: CorporationMemberAccess, 404: ErrorResponse},
    auth=AuthBearer(),
    summary="What the current user may see of a corporation's roster",
)
def get_corp_member_access(request, corporation_id: int):
    corporation = load_corporation(corporation_id)
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found")
    # Asked of the corporation itself: a member whose main is in it.
    allowed = status_rights(request.user)
    can_view = can_view_corporation_members(request.user, corporation)
    return {
        "can_view_members": can_view,
        "can_promote_trials": can_view
        and can_promote_corporation_trials(request.user, corporation),
        "can_put_on_leave": can_view and allowed(corporation, True),
        "can_restore_members": can_view and allowed(corporation, False),
        "can_view_characters": can_view_member_characters(
            request.user, corporation
        ),
        "can_edit_settings": can_edit_corporation_settings(
            request.user, corporation
        ),
        "can_view_departures": bool(
            corporation.track_exits and can_answer(request.user, corporation)
        ),
        "can_view_graduation": can_view_academy_graduation(
            request.user, corporation
        ),
        "can_view_economics": can_view_member_economics(
            request.user, corporation
        ),
        "activity_focus": corporation.activity_focus,
        "recruitment_active": corporation.recruitment_active,
    }


def member_rows(user, corporation) -> list[CorporationMemberDetails]:
    """The Members tab's rows as this user sees them. Whoever calls it has
    checked that they may see the roster."""
    members = corporation_members(corporation)
    rows = member_details(
        members,
        reveal_characters=can_view_member_characters(user, corporation),
        stats=corporation_stats(corporation.corporation_id),
        reveal_economics=can_view_member_economics(user, corporation),
        promotable=promotable_user_ids(
            user, corporation, [m.user_id for m in members if m.user_id]
        ),
    )
    if can_lead(user, corporation):
        with_history = members_with_history(members)
        for row in rows:
            row.has_alliance_history = row.character_id in with_history
    return rows


def promotable_user_ids(actor, corporation, user_ids) -> set[int]:
    """Trial members among these whom this viewer may promote: the rules of
    the bulk promote endpoint, which the Members tab's buttons call. The
    pilot's main character decides, not the corporation being viewed."""
    if not can_promote_corporation_trials(actor, corporation):
        return set()
    trials = UserCommunityStatus.objects.filter(
        user_id__in=user_ids, status=UserCommunityStatus.STATUS_TRIAL
    ).select_related("user")
    users = [row.user for row in trials]
    primaries = primary_characters_for_users({user.pk for user in users})
    allowed = trial_promotion_rights(actor)
    return {
        user.pk
        for user in users
        if allowed(primaries.get(user.pk))
        and not is_self_promotion(actor, user)
    }


# EveCharacter rows carry large JSON columns; load only what the roster uses.
MEMBER_FIELDS = (
    "character_id",
    "character_name",
    "corporation_id",
    "user_id",
    "user__username",
    "token_id",
    "esi_suspended",
    "exempt",
    "esi_token_level",
    "minmatar_standing",
)


def corporation_members(corporation) -> list[EveCharacter]:
    return list(
        EveCharacter.objects.filter(corporation_id=corporation.corporation_id)
        .select_related("user")
        .only(*MEMBER_FIELDS)
        .annotate(token_count=Count("token"))
    )


def member_details(
    members: list[EveCharacter],
    reveal_characters: bool = True,
    stats: dict | None = None,
    reveal_economics: bool = False,
    promotable: set[int] | None = None,
) -> list[CorporationMemberDetails]:
    """Roster rows. Fleets, kills and voice come from the cached stats (see
    stats_cache); they read as zero until the first refresh. Timezones come
    from the timezones app.
    """
    stats = stats or {}
    activity = stats.get("member_activity") or {}
    user_ids = [member.user_id for member in members if member.user_id]
    timezones = timezone_tags_for(user_ids)
    statuses = dict(
        UserCommunityStatus.objects.filter(user_id__in=user_ids).values_list(
            "user_id", "status"
        )
    )
    facts = stats.get("member_facts") or {}
    # Missing on a stats cache stored before #3266: the fields default.
    mining = stats.get("mining_facts") or {}
    buyback = stats.get("buyback_facts") or {}
    if not reveal_economics:
        # Per-pilot ISK and ore stay with the CEO and directors; the fields
        # read null. mining_scope is about the token, not the figures.
        mining = {
            character_id: {"mining_scope": row.get("mining_scope", False)}
            for character_id, row in mining.items()
        }
        buyback = {}
    tribes = _tribe_groups_by_user(user_ids)
    history = _status_history_by_user(user_ids)
    flags = active_flags(user_ids)
    # The review is a daily snapshot; someone promoted since is no longer
    # waiting on it.
    trial_ready = {
        user_id: reason
        for user_id, reason in _trial_ready_users().items()
        if statuses.get(user_id) == UserCommunityStatus.STATUS_TRIAL
    }
    players_by_user = {
        player.user_id: player
        for player in EvePlayer.objects.filter(
            user_id__in=user_ids
        ).select_related("primary_character")
    }
    response = []
    for character in members:
        metrics = activity.get(character.character_id, {})
        user_id = character.user_id
        detail = CorporationMemberDetails(
            character_id=character.character_id,
            character_name=character.character_name,
            esi_suspended=character.esi_suspended,
            exempt=character.exempt,
            registered=bool(character.token_id),
            needs_readd=needs_readd(character),
            token_count=character.token_count,
            token_level=character.esi_token_level or "",
            minmatar_standing=character.minmatar_standing,
            fleets_90d=metrics.get("fleets_90d", 0),
            kills_90d=metrics.get("kills_90d", 0),
            voice_hours_90d=metrics.get("voice_hours_90d", 0),
            timezone=timezones.get(user_id) or TimezoneTag(),
            community_status=statuses.get(user_id) if user_id else None,
            **facts.get(character.character_id, {}),
            **mining.get(character.character_id, {}),
            **buyback.get(character.character_id, {}),
            tribe_groups=tribes.get(user_id, []) if user_id else [],
            status_history=history.get(user_id, []) if user_id else [],
            dual_citizen=dual_citizen_summary(flags.get(user_id)),
            trial_ready=bool(user_id and user_id in trial_ready),
            trial_reason=trial_ready.get(user_id) if user_id else None,
            can_promote=user_id in (promotable or set()),
        )
        detail.last_active_at = _latest(
            detail.last_fleet_at, detail.last_mined_at, detail.last_buyback_at
        )
        if character.user:
            detail.user_name = character.user.username
        player = players_by_user.get(user_id) if user_id else None
        primary = player.primary_character if player else None
        if primary is not None:
            detail.primary_character_id = primary.character_id
            detail.primary_character_name = primary.character_name
        response.append(detail)
    if reveal_characters:
        return response
    return _one_row_per_person(members, response)


def _latest(*values: str | None) -> str | None:
    """The latest of ISO dates and datetimes (a date sorts by its day)."""
    present = [v for v in values if v]
    return max(present, key=lambda v: (v[:10], v)) if present else None


def _tribe_groups_by_user(user_ids: list[int]) -> dict[int, list[str]]:
    groups = defaultdict(list)
    for user_id, name in (
        TribeGroupMembership.objects.filter(
            user_id__in=user_ids,
            status=TribeGroupMembership.STATUS_ACTIVE,
            # A group with a hidden roster is not listed against a pilot.
            tribe_group__roster_hidden=False,
        )
        .order_by("tribe_group__name")
        .values_list("user_id", "tribe_group__name")
    ):
        if name not in groups[user_id]:
            groups[user_id].append(name)
    return groups


def _status_history_by_user(user_ids: list[int]) -> dict[int, list[dict]]:
    history = defaultdict(list)
    for user_id, to_status, changed_at in (
        UserCommunityStatusHistory.objects.filter(user_id__in=user_ids)
        .order_by("-changed_at")
        .values_list("user_id", "to_status", "changed_at")
    ):
        if len(history[user_id]) < STATUS_HISTORY_LIMIT:
            history[user_id].append(
                {"to_status": to_status, "changed_at": changed_at.isoformat()}
            )
    return history


def _trial_ready_users() -> dict[int, str]:
    """Trial members the latest health snapshot would approve, with why.

    Same review the People team works from (alliance.helpers.hygiene).
    """
    snapshot = (
        AllianceHealthSnapshot.objects.order_by("-computed_at")
        .only("payload")
        .first()
    )
    if snapshot is None:
        return {}
    trial = (snapshot.payload or {}).get("hygiene", {}).get("trial", {})
    rows = (trial.get("buckets") or {}).get("approve") or []
    return {
        row["user_id"]: row.get("reason") or ""
        for row in rows
        if row.get("user_id")
    }


def _one_row_per_person(
    members: list[EveCharacter], rows: list[CorporationMemberDetails]
) -> list[CorporationMemberDetails]:
    """Collapse each linked person to one row without naming their characters.

    The row shows the person's primary (or one in-corp character when no
    primary is set) and only counts the rest, so the response never maps a
    character to its owner.
    """
    by_user = defaultdict(list)
    people = []
    for character, row in zip(members, rows):
        if character.user_id:
            by_user[character.user_id].append(row)
        else:
            people.append(row)
    for group in by_user.values():
        people.append(_person_row(group))
    return people


def _person_row(group: list[CorporationMemberDetails]):
    primary_id = group[0].primary_character_id
    identity = next(
        (row for row in group if row.character_id == primary_id), None
    )
    if identity is None and primary_id is None:
        identity = min(group, key=lambda row: row.character_name.lower())
    in_corp_identity = identity is not None
    return CorporationMemberDetails(
        character_id=identity.character_id if identity else primary_id,
        character_name=(
            identity.character_name
            if identity
            else group[0].primary_character_name
        ),
        primary_character_id=primary_id,
        primary_character_name=group[0].primary_character_name,
        registered=any(row.registered for row in group),
        exempt=identity.exempt if identity else False,
        esi_suspended=identity.esi_suspended if identity else False,
        needs_readd=any(row.needs_readd for row in group),
        token_count=sum(row.token_count for row in group),
        token_level=identity.token_level if identity else "",
        # A fleet two alts sat in counts once for the person.
        fleets_90d=(
            group[0].person_fleets_90d
            if group[0].person_fleets_90d is not None
            else sum(row.fleets_90d for row in group)
        ),
        kills_90d=sum(row.kills_90d for row in group),
        # Voice hours are tracked per person, so every row carries the same.
        voice_hours_90d=max(row.voice_hours_90d for row in group),
        timezone=group[0].timezone,
        community_status=group[0].community_status,
        dual_citizen=group[0].dual_citizen,
        corp_joined_at=min(
            (row.corp_joined_at for row in group if row.corp_joined_at),
            default=None,
        ),
        last_fleet_at=max(
            (row.last_fleet_at for row in group if row.last_fleet_at),
            default=None,
        ),
        # Already per person, repeated on each of their characters.
        person_fleets_90d=group[0].person_fleets_90d,
        weekly_fleets=group[0].weekly_fleets,
        top_hull_id=group[0].top_hull_id,
        top_hull_name=group[0].top_hull_name,
        # Mining and buyback are per person already (#3266).
        last_mined_at=group[0].last_mined_at,
        mined_m3_90d=group[0].mined_m3_90d,
        weekly_mined_m3=group[0].weekly_mined_m3,
        mining_days_90d=group[0].mining_days_90d,
        mining_fleets_90d=group[0].mining_fleets_90d,
        last_mining_fleet_at=group[0].last_mining_fleet_at,
        mining_scope=any(row.mining_scope for row in group),
        buyback_contracts_90d=group[0].buyback_contracts_90d,
        buyback_isk_90d=group[0].buyback_isk_90d,
        buyback_m3_90d=group[0].buyback_m3_90d,
        weekly_buyback_isk=group[0].weekly_buyback_isk,
        last_buyback_at=group[0].last_buyback_at,
        last_active_at=max(
            (row.last_active_at for row in group if row.last_active_at),
            key=lambda v: (v[:10], v),
            default=None,
        ),
        tribe_groups=group[0].tribe_groups,
        status_history=group[0].status_history,
        trial_ready=group[0].trial_ready,
        trial_reason=group[0].trial_reason,
        can_promote=group[0].can_promote,
        characters_hidden=True,
        hidden_character_count=len(group) - (1 if in_corp_identity else 0),
    )
