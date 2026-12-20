"""What a chief sees when reviewing a pilot: the queue, why they qualify
(each asset and where it is, each skill per character), their characters,
activity against their corp, their trial, activity in the group and the
group's earlier decisions about them. Also the group's audit log.

See docs/tribes/membership-review.md.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Iterable, Optional

from django.db.models import Count, Sum
from django.utils import timezone

from alliance.helpers.trial_peers import (
    TIER_KEYS,
    compare_in_corp,
    corp_trial_length,
    percentile,
    tier_index,
)
from alliance.helpers.trial_report import (
    fleet_ships,
    helpful_role,
    latest_payload,
)
from applications.l3arn import is_academy
from eveonline.helpers.characters.identity import primary_characters_for_users
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterCorporationHistory,
    EveCharacterKillmailAttacker,
    EveCorporation,
)
from eveonline.models.characters import EveCharacterSkill
from fleets.models import EveFleetInstanceMember
from groups.models import UserCommunityStatus, UserCommunityStatusHistory
from tribes.helpers.membership_decisions import chief_name, reason_label
from tribes.helpers.requirements import characters_meeting_requirements_batch
from tribes.helpers.trial_requirements import application_blocked_by_trial
from tribes.models import (
    TribeGroup,
    TribeGroupMembership,
    TribeGroupMembershipHistory,
)

WINDOW_DAYS = 90
AUDIT_LIMIT = 200

VIEW_REQUESTS = "requests"
VIEW_MEMBERS = "members"
VIEW_INACTIVE = "inactive"
VIEWS = (VIEW_REQUESTS, VIEW_MEMBERS, VIEW_INACTIVE)

# Queue row states. A request is qualified or not; a member is active or
# unqualified (no longer meets the requirements); a former member inactive.
QUALIFIED = "qualified"
UNQUALIFIED = "unqualified"
ACTIVE = "active"
INACTIVE = "inactive"

# History reasons that end a membership after it was active.
FORMER_REASONS = ("left", "removed", "inactive")


def _days(since: Optional[datetime], now: datetime) -> Optional[int]:
    return None if since is None else max(0, (now - since).days)


def _corp_tickers(corporation_ids: Iterable[int]) -> dict[int, str]:
    return dict(
        EveCorporation.objects.filter(
            corporation_id__in=[c for c in corporation_ids if c]
        ).values_list("corporation_id", "ticker")
    )


def _applied_at(
    memberships: list[TribeGroupMembership],
) -> dict[int, datetime]:
    """When each membership last became pending (the current application)."""
    applied: dict[int, datetime] = {}
    for (
        membership_id,
        changed_at,
    ) in TribeGroupMembershipHistory.objects.filter(
        membership__in=memberships,
        to_status=TribeGroupMembership.STATUS_PENDING,
    ).values_list(
        "membership_id", "changed_at"
    ):
        if changed_at > applied.get(membership_id, changed_at - timedelta(1)):
            applied[membership_id] = changed_at
    return applied


def _qualified_users(
    tribe_group: TribeGroup, memberships: list[TribeGroupMembership]
) -> set[int]:
    """Users with a committed character meeting the group's requirements."""
    characters = [
        mc.character
        for membership in memberships
        for mc in membership.characters.all()
    ]
    # Location-aware, so the chip agrees with the review's Counts column.
    meeting = characters_meeting_requirements_batch(
        characters, tribe_group, respect_locations=True
    )
    return {
        membership.user_id
        for membership in memberships
        if any(
            mc.character.character_id in meeting
            for mc in membership.characters.all()
        )
    }


def _memberships(tribe_group: TribeGroup, view: str):
    qs = TribeGroupMembership.objects.filter(tribe_group=tribe_group)
    if view == VIEW_REQUESTS:
        qs = qs.filter(status=TribeGroupMembership.STATUS_PENDING)
    elif view == VIEW_MEMBERS:
        qs = qs.filter(status=TribeGroupMembership.STATUS_ACTIVE)
    else:
        former = TribeGroupMembershipHistory.objects.filter(
            membership__tribe_group=tribe_group,
            from_status=TribeGroupMembership.STATUS_ACTIVE,
            to_status=TribeGroupMembership.STATUS_INACTIVE,
        ).values("membership_id")
        qs = qs.filter(
            status=TribeGroupMembership.STATUS_INACTIVE, pk__in=former
        )
    # The user and their community status ride along: the trial check and
    # the name fallback read them for every row.
    return list(
        qs.select_related("user", "user__community_status").prefetch_related(
            "characters__character"
        )
    )


def queue(tribe_group: TribeGroup, view: str) -> dict[str, Any]:
    """The left-hand list for one view, and the filter counts.

    Requests: oldest application first. Members: longest-serving first,
    unqualified ones flagged. Inactive: former members, latest leaver first.
    """
    now = timezone.now()
    memberships = _memberships(tribe_group, view)
    mains = primary_characters_for_users(m.user_id for m in memberships)
    tickers = _corp_tickers(
        main.corporation_id for main in mains.values() if main
    )
    applied = _applied_at(memberships) if view == VIEW_REQUESTS else {}
    qualified = (
        _qualified_users(tribe_group, memberships)
        if view != VIEW_INACTIVE
        else set()
    )
    rows = []
    for membership in memberships:
        main = mains.get(membership.user_id)
        if view == VIEW_REQUESTS:
            since = applied.get(membership.pk, membership.created_at)
            ok = membership.user_id in qualified and not (
                application_blocked_by_trial(membership.user, tribe_group)
            )
            state = QUALIFIED if ok else UNQUALIFIED
        elif view == VIEW_MEMBERS:
            since = membership.approved_at or membership.created_at
            state = ACTIVE if membership.user_id in qualified else UNQUALIFIED
        else:
            since = membership.left_at or membership.created_at
            state = INACTIVE
        rows.append(
            {
                "membership_id": membership.pk,
                "user_id": membership.user_id,
                "character_id": main.character_id if main else None,
                "character_name": (
                    main.character_name if main else membership.user.username
                ),
                "corporation_ticker": (
                    tickers.get(main.corporation_id) if main else None
                ),
                "since": since.isoformat(),
                "days": _days(since, now),
                "state": state,
            }
        )
    if view == VIEW_INACTIVE:
        rows.sort(key=lambda row: row["since"], reverse=True)
    else:
        rows.sort(key=lambda row: row["since"])
    return {"view": view, "rows": rows}


def counts(
    tribe_group: TribeGroup, known: Optional[dict[str, list]] = None
) -> dict[str, int]:
    """Tab and filter counts for the page header and chips. ``known`` holds
    rows a caller already built ({view: rows}), so no view is built twice."""
    known = known or {}

    def rows(view: str) -> list:
        if view not in known:
            known[view] = queue(tribe_group, view)["rows"]
        return known[view]

    requests = rows(VIEW_REQUESTS)
    members = rows(VIEW_MEMBERS)
    inactive = rows(VIEW_INACTIVE)
    return {
        "requests": len(requests),
        "requests_qualified": sum(r["state"] == QUALIFIED for r in requests),
        "requests_unqualified": sum(
            r["state"] == UNQUALIFIED for r in requests
        ),
        "members": len(members),
        "members_active": sum(r["state"] == ACTIVE for r in members),
        "members_unqualified": sum(r["state"] == UNQUALIFIED for r in members),
        "members_inactive": len(inactive),
    }


# ----------------------------------------------------------------- review


def _corp_tenure(main: Optional[EveCharacter]) -> Optional[datetime]:
    """When the main joined their current corp."""
    if not main or not main.corporation_id:
        return None
    row = (
        EveCharacterCorporationHistory.objects.filter(
            character=main, corporation_id=main.corporation_id
        )
        .order_by("-start_date")
        .first()
    )
    return row.start_date if row else None


def _characters(user, committed_ids: set[int], main_id) -> list[dict]:
    characters = list(
        EveCharacter.objects.filter(user=user).order_by("character_name")
    )
    corp_names = dict(
        EveCorporation.objects.filter(
            corporation_id__in={c.corporation_id for c in characters}
        ).values_list("corporation_id", "name")
    )
    skill_points = dict(
        EveCharacterSkill.objects.filter(character__in=characters)
        .values("character_id")
        .annotate(total=Sum("skill_points"))
        .values_list("character_id", "total")
    )
    rows = [
        {
            "character_id": c.character_id,
            "character_name": c.character_name,
            "corporation_name": corp_names.get(c.corporation_id),
            "is_main": c.character_id == main_id,
            "applied": c.character_id in committed_ids,
            "skill_points": skill_points.get(c.pk),
        }
        for c in characters
    ]
    # Main first, then the ones that applied, then the rest.
    rows.sort(key=lambda r: (not r["is_main"], not r["applied"]))
    return rows


def _asset_evidence(requirement, characters: list[EveCharacter]) -> dict:
    """Every hull of the requirement's types on the account, where it is
    and whether it counts (at a required location, or anywhere when none)."""
    types = [at for at in requirement.asset_types.all() if at.eve_type_id]
    if not types:
        return {}
    locations = {
        at.eve_type_id: {loc.location_id for loc in at.locations.all()}
        for at in types
    }
    minimum = {at.eve_type_id: getattr(at, "minimum_count", 1) for at in types}
    names = {c.pk: c.character_name for c in characters}
    assets = list(
        EveCharacterAsset.objects.filter(
            character__in=characters, type_id__in=list(locations)
        ).order_by("type_name", "location_name")
    )
    rows = []
    counted: dict[int, int] = defaultdict(int)
    for asset in assets:
        wanted = locations.get(asset.type_id) or set()
        counts_here = not wanted or asset.location_id in wanted
        if counts_here:
            counted[asset.type_id] += 1
        rows.append(
            {
                "type_id": asset.type_id,
                "type_name": asset.type_name,
                "character_name": names.get(asset.character_id, ""),
                "location_name": asset.location_name,
                "counts": counts_here,
            }
        )
    # Counting hulls first, as the chief reads down for the ones that count.
    rows.sort(key=lambda r: not r["counts"])
    met = any(counted[t] >= minimum[t] for t in minimum)
    hulls = [at.eve_type.name for at in types if at.eve_type]
    title = " or ".join(hulls[:2]) + (
        f" +{len(hulls) - 2}" if len(hulls) > 2 else ""
    )
    return {
        "assets_title": title,
        "assets_on_staging": any(locations.values()),
        "assets": rows,
        "assets_met": met,
        "assets_counted": sum(counted.values()),
        "asset_characters": len({r["character_name"] for r in rows}),
    }


def _skill_evidence(requirement, characters: list[EveCharacter]) -> dict:
    """Each required skill with every applied character's level."""
    skills = [s for s in requirement.qualifying_skills.all() if s.eve_type_id]
    if not skills:
        return {}
    levels: dict[tuple[int, int], int] = {
        (character_id, skill_id): level
        for character_id, skill_id, level in EveCharacterSkill.objects.filter(
            character__in=characters,
            skill_id__in=[s.eve_type_id for s in skills],
        ).values_list("character_id", "skill_id", "skill_level")
    }
    rows = [
        {
            "skill_id": s.eve_type_id,
            "skill_name": (
                s.eve_type.name if s.eve_type else str(s.eve_type_id)
            ),
            "minimum_level": s.minimum_level,
            "levels": [
                levels.get((c.pk, s.eve_type_id), 0) for c in characters
            ],
        }
        for s in skills
    ]
    complete = [
        all(row["levels"][i] >= row["minimum_level"] for row in rows)
        for i in range(len(characters))
    ]
    return {
        "skill_characters": [c.character_name for c in characters],
        "skills": rows,
        "skills_met": any(complete),
        "skills_complete": [
            sum(row["levels"][i] >= row["minimum_level"] for row in rows)
            for i in range(len(characters))
        ],
    }


def _requirements(tribe_group: TribeGroup, characters: list[EveCharacter]):
    requirements = tribe_group.requirements.prefetch_related(
        "asset_types__eve_type",
        "asset_types__locations",
        "qualifying_skills__eve_type",
    )
    rows = []
    for requirement in requirements:
        assets = _asset_evidence(requirement, characters)
        skills = _skill_evidence(requirement, characters)
        parts = [
            p
            for p in (assets.get("assets_met"), skills.get("skills_met"))
            if p is not None
        ]
        rows.append(
            {
                "requirement_id": requirement.pk,
                "met": bool(parts) and all(parts),
                **assets,
                **skills,
            }
        )
    return rows


def _full_member_since(user) -> Optional[datetime]:
    row = (
        UserCommunityStatusHistory.objects.filter(
            user=user, to_status=UserCommunityStatus.STATUS_ACTIVE
        )
        .order_by("-changed_at")
        .first()
    )
    return row.changed_at if row else None


def _trial_window(user) -> Optional[tuple]:
    """Start and end of the pilot's latest trial (end None if still on it)."""
    started = (
        UserCommunityStatusHistory.objects.filter(
            user=user, to_status=UserCommunityStatus.STATUS_TRIAL
        )
        .order_by("-changed_at")
        .first()
    )
    if started is None:
        return None
    ended = (
        UserCommunityStatusHistory.objects.filter(
            user=user,
            from_status=UserCommunityStatus.STATUS_TRIAL,
            to_status=UserCommunityStatus.STATUS_ACTIVE,
            changed_at__gte=started.changed_at,
        )
        .select_related("changed_by")
        .order_by("changed_at")
        .first()
    )
    return (
        started.changed_at,
        ended.changed_at if ended else None,
        chief_name(ended.changed_by) if ended and ended.changed_by else None,
    )


def _kill_count(
    character_ids: list[int], start: datetime, end: datetime
) -> int:
    """Killmails in [start, end) the characters attacked on, not their own
    losses. One query bounded by the window, however long their history."""
    return (
        EveCharacterKillmailAttacker.objects.filter(
            character_id__in=character_ids,
            killmail__killmail_time__gte=start,
            killmail__killmail_time__lt=end,
        )
        .exclude(killmail__victim_character_id__in=character_ids)
        .values("killmail_id")
        .distinct()
        .count()
    )


def _trial(
    user, character_ids: list[int], corporation_id, now, payload
) -> Optional[dict]:
    window = _trial_window(user)
    if window is None:
        return None
    start, end, promoted_by = window
    stop = end or now
    days = max(1, (stop - start).days)
    fleets = [
        f
        for f in fleet_ships(character_ids, since=start, until=stop)
        if start <= f["start_time"] <= stop
    ]
    weeks = max(1, -(-days // 7))
    weekly = [0] * weeks
    for fleet in fleets:
        index = min(weeks - 1, (fleet["start_time"] - start).days // 7)
        weekly[index] += 1
    academy = is_academy(user)
    doctrine = [f for f in fleets if f["role"] is not None]
    average = corp_trial_length(payload, corporation_id)
    return {
        "started_at": start.isoformat(),
        "ended_at": end.isoformat() if end else None,
        "promoted_by": promoted_by,
        "days": days,
        "average_days": average["days"] if average else None,
        "average_scope": average["scope"] if average else None,
        "weekly_fleets": weekly,
        "doctrine_fleets": len(doctrine),
        "helpful_fleets": sum(
            helpful_role(f["role"], academy) for f in doctrine
        ),
        "kills": _kill_count(character_ids, start, stop),
    }


def _compare(user_id: int, payload) -> Optional[dict]:
    compare = compare_in_corp(payload, user_id)
    if compare is None:
        return None
    corp = EveCorporation.objects.filter(
        corporation_id=compare["corporation_id"]
    ).first()
    return {**compare, "corporation_name": corp.name if corp else None}


def _group_activity(
    tribe_group: TribeGroup, membership: TribeGroupMembership, now: datetime
) -> dict:
    """Group fleets and kills in the group's hulls over 90 days, as tiers
    against the group's other members, and the last group fleet."""
    since = now - timedelta(days=WINDOW_DAYS)
    member_users = list(
        TribeGroupMembership.objects.filter(
            tribe_group=tribe_group, status=TribeGroupMembership.STATUS_ACTIVE
        ).values_list("user_id", flat=True)
    )
    owner: dict[int, int] = dict(
        EveCharacter.objects.filter(user_id__in=member_users).values_list(
            "character_id", "user_id"
        )
    )
    fleets: dict[int, set] = defaultdict(set)
    last_at: Optional[datetime] = None
    last_ship: Optional[str] = None
    for (
        character_id,
        instance_id,
        joined,
        ship,
    ) in EveFleetInstanceMember.objects.filter(
        character_id__in=list(owner),
        join_time__gte=since,
        eve_fleet_instance__eve_fleet__host_group=tribe_group,
    ).values_list(
        "character_id", "eve_fleet_instance_id", "join_time", "ship_name"
    ):
        user_id = owner[character_id]
        fleets[user_id].add(instance_id)
        if user_id == membership.user_id and (
            last_at is None or joined > last_at
        ):
            last_at, last_ship = joined, ship
    hull_ids = [
        at.eve_type_id
        for requirement in tribe_group.requirements.prefetch_related(
            "asset_types"
        )
        for at in requirement.asset_types.all()
        if at.eve_type_id
    ]
    kills: dict[int, int] = defaultdict(int)
    if hull_ids:
        for character_id, n in (
            EveCharacterKillmailAttacker.objects.filter(
                character_id__in=list(owner),
                ship_type_id__in=hull_ids,
                killmail__killmail_time__gte=since,
            )
            .values("character_id")
            .annotate(n=Count("killmail_id", distinct=True))
            .values_list("character_id", "n")
        ):
            kills[owner[character_id]] += n

    def tier(values: dict[int, int]) -> Optional[str]:
        pool = sorted(values.get(uid, 0) for uid in member_users)
        if not pool:
            return None
        pct = percentile(values.get(membership.user_id, 0), pool)
        return None if pct is None else TIER_KEYS[tier_index(pct)]

    fleet_counts = {uid: len(ids) for uid, ids in fleets.items()}
    return {
        "fleets": fleet_counts.get(membership.user_id, 0),
        "fleets_tier": tier(fleet_counts),
        "kills": kills.get(membership.user_id, 0),
        "kills_tier": tier(kills) if hull_ids else None,
        "last_fleet_at": last_at.isoformat() if last_at else None,
        "last_fleet_ship": last_ship,
    }


def history_kind(row: TribeGroupMembershipHistory) -> str:
    """applied, approved, denied, left, removed or inactive."""
    if row.to_status == TribeGroupMembership.STATUS_PENDING:
        return "applied"
    if row.to_status == TribeGroupMembership.STATUS_ACTIVE:
        return "approved"
    return row.reason or "inactive"


def _history_row(row: TribeGroupMembershipHistory, names: dict) -> dict:
    return {
        "id": row.pk,
        "kind": history_kind(row),
        "at": row.changed_at.isoformat(),
        "by_name": names.get(row.changed_by_id),
        "by_self": row.changed_by_id == row.membership.user_id,
        "reason": row.decision_reason or None,
        "reason_label": reason_label(row.decision_reason) or None,
        "message": row.message or None,
        "reapply_after": (
            row.reapply_after.isoformat() if row.reapply_after else None
        ),
    }


def _names(user_ids: Iterable[int]) -> dict[int, str]:
    return {
        uid: main.character_name
        for uid, main in primary_characters_for_users(
            [u for u in user_ids if u]
        ).items()
    }


def history(membership: TribeGroupMembership) -> list[dict]:
    """This pilot's decisions in the group, newest first. For a pending
    request the current application is left out: it is the one on screen."""
    rows = list(
        TribeGroupMembershipHistory.objects.filter(membership=membership)
        .select_related("membership")
        .order_by("-changed_at", "-pk")
    )
    if (
        membership.status == TribeGroupMembership.STATUS_PENDING
        and rows
        and rows[0].to_status == TribeGroupMembership.STATUS_PENDING
    ):
        rows = rows[1:]
    names = _names(r.changed_by_id for r in rows)
    return [_history_row(row, names) for row in rows]


def review(membership: TribeGroupMembership) -> dict[str, Any]:
    """Everything on the right-hand review pane for one pilot."""
    now = timezone.now()
    tribe_group = membership.tribe_group
    user = membership.user
    main = primary_characters_for_users([user.pk]).get(user.pk)
    committed = [mc.character for mc in membership.characters.all()]
    committed_ids = {c.character_id for c in committed}
    corp = (
        EveCorporation.objects.filter(
            corporation_id=main.corporation_id
        ).first()
        if main
        else None
    )
    joined_corp = _corp_tenure(main)
    applied = _applied_at([membership]).get(
        membership.pk, membership.created_at
    )
    all_character_ids = list(
        EveCharacter.objects.filter(user=user).values_list(
            "character_id", flat=True
        )
    )
    trial_required = tribe_group.require_off_trial
    on_trial = UserCommunityStatus.objects.filter(
        user=user, status=UserCommunityStatus.STATUS_TRIAL
    ).exists()
    full_since = _full_member_since(user)
    is_member = membership.status == TribeGroupMembership.STATUS_ACTIVE
    # The health snapshot is a large JSON row: read it once per review.
    payload = latest_payload()
    return {
        "membership_id": membership.pk,
        "group_name": tribe_group.name,
        "welcome_note": tribe_group.welcome_note,
        "status": membership.status,
        "character_id": main.character_id if main else None,
        "character_name": main.character_name if main else user.username,
        "corporation_id": main.corporation_id if main else None,
        "corporation_name": corp.name if corp else None,
        "corporation_joined_at": (
            joined_corp.isoformat() if joined_corp else None
        ),
        "corporation_days": _days(joined_corp, now),
        "applied_at": applied.isoformat(),
        "waiting_days": _days(applied, now),
        "approved_at": (
            membership.approved_at.isoformat()
            if membership.approved_at
            else None
        ),
        "member_days": _days(membership.approved_at, now),
        "characters": _characters(
            user, committed_ids, main.character_id if main else None
        ),
        "requirements": _requirements(tribe_group, committed),
        "trial_requirement": (
            {
                "met": not on_trial,
                "full_member_since": (
                    full_since.isoformat() if full_since else None
                ),
            }
            if trial_required
            else None
        ),
        "compare": _compare(user.pk, payload),
        "trial": (
            None
            if is_member
            else _trial(
                user,
                all_character_ids,
                main.corporation_id if main else None,
                now,
                payload,
            )
        ),
        "group_activity": (
            _group_activity(tribe_group, membership, now)
            if is_member
            else None
        ),
        "history": history(membership),
    }


# -------------------------------------------------------------- audit log


def audit_log(tribe_group: TribeGroup, limit: int = AUDIT_LIMIT) -> list[dict]:
    """Every membership change in the group, newest first."""
    rows = list(
        TribeGroupMembershipHistory.objects.filter(
            membership__tribe_group=tribe_group
        )
        .select_related("membership")
        .order_by("-changed_at", "-pk")[:limit]
    )
    names = _names(
        {r.changed_by_id for r in rows} | {r.membership.user_id for r in rows}
    )
    mains = primary_characters_for_users({r.membership.user_id for r in rows})
    return [
        {
            **_history_row(row, names),
            "membership_id": row.membership_id,
            "pilot_name": names.get(row.membership.user_id) or "",
            "pilot_character_id": (
                mains[row.membership.user_id].character_id
                if row.membership.user_id in mains
                else None
            ),
        }
        for row in rows
    ]
