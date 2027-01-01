"""Pilot feature access evaluation."""

from __future__ import annotations

import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from django.db.models import Exists, OuterRef, Q

from django.contrib.auth.models import AnonymousUser, User

from eveonline.models import EveCharacter
from groups.features.registry import FEATURE_DEFINITIONS
from groups.features.types import FeatureScope
from groups.models import (
    FeatureCharacter,
    PilotFeature,
    UserAffiliation,
    UserCommunityStatus,
)
from tribes.models import TribeGroup, TribeGroupMembership

FEATURE_DENIED_DETAIL = "feature_denied"

# Why can_use_feature said no, sent as ``reason`` next to
# FEATURE_DENIED_DETAIL so the site can tell the pilot what to do.
DENIAL_ACCOUNT_INACTIVE = "account_inactive"
DENIAL_AFFILIATION = "affiliation"
DENIAL_NOT_ELIGIBLE = "not_eligible"
_CACHE_TTL_SECONDS = 30


@dataclass(frozen=True)
class _FeatureSnapshot:
    code: str
    scope: str
    legacy_permission: str
    staff_permission: str
    deny_community_statuses: tuple[str, ...]
    affiliation_ids: frozenset[int]
    tribe_group_ids: frozenset[int]
    auth_group_ids: frozenset[int]


# The features that are on, and those switched off (is_active), apart so
# nothing reads the second as on. One tuple, so a thread never sees halves of
# two rebuilds.
_feature_cache: (
    tuple[dict[str, _FeatureSnapshot], dict[str, _FeatureSnapshot]] | None
) = None
_feature_cache_at: float | None = None

# Per-user lookups shared across one get_user_feature_codes() call. Outside
# that call every lookup hits the database, as before, so long-lived user
# objects never see stale affiliation or membership data.
_batch_memo: ContextVar[dict | None] = ContextVar(
    "feature_batch_memo", default=None
)


def _memoized(user, key: str, compute):
    memo = _batch_memo.get()
    if memo is None or memo.get("user_pk") != user.pk:
        return compute()
    if key not in memo:
        memo[key] = compute()
    return memo[key]


@contextmanager
def feature_batch(user):
    """Share per-user lookups across many feature checks for one user.

    Use it around a loop of can_use_feature calls (e.g. one per tribe
    group) inside a single request; nothing outlives the block.
    """
    if _batch_memo.get() is not None or not getattr(user, "pk", None):
        yield
        return
    token = _batch_memo.set({"user_pk": user.pk})
    try:
        yield
    finally:
        _batch_memo.reset(token)


def clear_feature_cache() -> None:
    """Clear the in-process feature cache (for tests)."""
    global _feature_cache, _feature_cache_at  # pylint: disable=global-statement
    _feature_cache = None
    _feature_cache_at = None


def _load_feature_cache() -> dict[str, _FeatureSnapshot]:
    """The features that are switched on."""
    return _load_features()[0]


def _load_features() -> (
    tuple[dict[str, _FeatureSnapshot], dict[str, _FeatureSnapshot]]
):
    """(on, switched off)"""
    global _feature_cache, _feature_cache_at  # pylint: disable=global-statement
    now = time.monotonic()
    if (
        _feature_cache is not None
        and _feature_cache_at is not None
        and now - _feature_cache_at < _CACHE_TTL_SECONDS
    ):
        return _feature_cache
    features = PilotFeature.objects.prefetch_related(
        "affiliations",
        "tribe_groups",
        "auth_groups",
    )
    snapshots: dict[str, _FeatureSnapshot] = {}
    switched_off: dict[str, _FeatureSnapshot] = {}
    for feature in features:
        # .all() reads the prefetch; .values_list() or .filter() on the
        # relation would run a query per feature (#3529), so a rebuild is
        # four queries however many features there are.
        target = snapshots if feature.is_active else switched_off
        target[feature.code] = _FeatureSnapshot(
            code=feature.code,
            scope=feature.scope,
            legacy_permission=feature.legacy_permission or "",
            staff_permission=feature.staff_permission or "",
            deny_community_statuses=tuple(
                feature.deny_community_statuses or []
            ),
            affiliation_ids=frozenset(
                row.pk for row in feature.affiliations.all()
            ),
            tribe_group_ids=frozenset(
                row.pk for row in feature.tribe_groups.all()
            ),
            auth_group_ids=frozenset(
                row.pk for row in feature.auth_groups.all()
            ),
        )
    _feature_cache = (snapshots, switched_off)
    _feature_cache_at = now
    return snapshots, switched_off


def _get_feature(
    code: str, *, ignore_switch: bool = False
) -> _FeatureSnapshot | None:
    """The feature's settings; None while it is switched off (``is_active``),
    unless ``ignore_switch``."""
    switched_on, switched_off = _load_features()
    feature = switched_on.get(code)
    if feature is None and ignore_switch:
        return switched_off.get(code)
    return feature


def feature_configured(code: str) -> bool:
    """True once the feature has an active row wired to an affiliation."""
    return bool(_feature_affiliation_ids(code))


def _feature_affiliation_ids(
    code: str, *, ignore_switch: bool = False
) -> frozenset[int]:
    feature = _get_feature(code, ignore_switch=ignore_switch)
    if feature is None:
        return frozenset()
    return feature.affiliation_ids


def tribe_group_configured_affiliation_ids(
    tribe_group,
) -> frozenset[int] | None:
    """Return group M2M PKs when non-empty, else None."""
    cache = getattr(tribe_group, "_prefetched_objects_cache", None)
    if cache is not None and "allowed_affiliations" in cache:
        ids = frozenset(a.pk for a in tribe_group.allowed_affiliations.all())
    else:
        ids = frozenset(
            tribe_group.allowed_affiliations.values_list("pk", flat=True)
        )
    return ids if ids else None


def tribe_group_effective_affiliation_ids(
    tribe_group,
    *,
    feature_code: str,
    ignore_switch: bool = False,
) -> frozenset[int]:
    """Effective affiliation allowlist for a tribe group (group override or feature)."""
    configured = tribe_group_configured_affiliation_ids(tribe_group)
    if configured is not None:
        return configured
    return _feature_affiliation_ids(feature_code, ignore_switch=ignore_switch)


def user_affiliation(user):
    if user is None or isinstance(user, AnonymousUser):
        return None

    def compute():
        row = (
            UserAffiliation.objects.filter(user=user)
            .select_related("affiliation")
            .first()
        )
        return row.affiliation if row else None

    return _memoized(user, "affiliation", compute)


def user_community_status(user) -> str | None:
    if user is None or isinstance(user, AnonymousUser):
        return None

    def compute():
        try:
            return user.community_status.status
        except UserCommunityStatus.DoesNotExist:
            return None

    return _memoized(user, "community_status", compute)


def _has_legacy_permission(user, permission: str) -> bool:
    if not permission:
        return False
    return user.has_perm(permission)


def _community_status_blocks_scope(feature: _FeatureSnapshot, user) -> bool:
    status = user_community_status(user)
    if not status:
        return False
    return status in feature.deny_community_statuses


def _evaluate_affiliation(feature: _FeatureSnapshot, user) -> bool:
    affiliation = user_affiliation(user)
    if affiliation is None:
        return False
    return affiliation.pk in feature.affiliation_ids


def _evaluate_tribe_membership(
    feature: _FeatureSnapshot, user, tribe_group=None
) -> bool:
    if not feature.tribe_group_ids:
        return False
    if tribe_group is None and _batch_memo.get() is not None:
        return bool(_active_tribe_group_ids(user) & feature.tribe_group_ids)
    qs = TribeGroupMembership.objects.filter(
        user=user,
        status=TribeGroupMembership.STATUS_ACTIVE,
        tribe_group_id__in=feature.tribe_group_ids,
    )
    if tribe_group is not None:
        qs = qs.filter(tribe_group_id=tribe_group.pk)
    return qs.exists()


def _active_tribe_group_ids(user) -> frozenset[int]:
    return _memoized(
        user,
        "active_tribe_group_ids",
        lambda: frozenset(
            TribeGroupMembership.objects.filter(
                user=user,
                status=TribeGroupMembership.STATUS_ACTIVE,
            ).values_list("tribe_group_id", flat=True)
        ),
    )


def _executor_user_id(user):
    """The alliance executor's user id, who leads chiefless tribes."""
    # pylint: disable-next=import-outside-toplevel
    from tribes.helpers.executor import executor_user_id

    return _memoized(user, "executor_user_id", executor_user_id)


def leads_chiefless_tribe(user, tribe) -> bool:
    """Interim chief: a tribe without a chief is led by the executor.

    Inside a ``feature_batch`` the executor is looked up once, however
    many tribes are checked.
    """
    if tribe.chief_id:
        return False
    executor_id = _executor_user_id(user)
    return executor_id is not None and executor_id == user.pk


def _leads_group(user, tribe_group) -> bool:
    """A group chief (any timezone seat), its tribe's chief, or the executor
    for a chiefless tribe."""
    if tribe_group.pk in _chief_tribe_group_ids(user):
        return True
    if tribe_group.tribe.chief_id == user.pk:
        return True
    return leads_chiefless_tribe(user, tribe_group.tribe)


def _chief_tribe_group_ids(user) -> frozenset[int]:
    """Tribe groups the user leads, from any of the group's timezone seats
    or as chief of the tribe (or
    as the executor standing in for a tribe without a chief)."""

    def compute():
        # pylint: disable-next=import-outside-toplevel
        from tribes.helpers.executor import user_is_executor_q

        lead = Q(chief_seats__user_id=user.pk) | Q(tribe__chief_id=user.pk)
        executor = user_is_executor_q(user.pk)
        if executor is not None:
            # One query: the executor check is a subquery.
            lead |= Q(tribe__chief_id__isnull=True) & executor
        return frozenset(
            TribeGroup.objects.filter(lead)
            .values_list("pk", flat=True)
            .distinct()
        )

    return _memoized(user, "chief_tribe_group_ids", compute)


def _evaluate_tribe_group_target(
    feature: _FeatureSnapshot, user, tribe_group
) -> bool:
    if tribe_group is None:
        return False
    affiliation = user_affiliation(user)
    if affiliation is None:
        return False
    allowed_ids = tribe_group_effective_affiliation_ids(
        tribe_group,
        feature_code=feature.code,
        # can_use_feature already checked the switch.
        ignore_switch=True,
    )
    return affiliation.pk in allowed_ids


def _evaluate_tribe_chief(
    feature: _FeatureSnapshot, user, tribe=None, tribe_group=None
) -> bool:
    staff_perm = feature.staff_permission or feature.legacy_permission
    if staff_perm and _has_legacy_permission(user, staff_perm):
        return True
    if tribe_group is not None:
        if (
            feature.tribe_group_ids
            and tribe_group.pk not in feature.tribe_group_ids
        ):
            return False
        return _leads_group(user, tribe_group)
    if tribe is not None:
        if tribe.chief_id == user.pk:
            return True
        return leads_chiefless_tribe(user, tribe)
    if not feature.tribe_group_ids:
        return False
    if _batch_memo.get() is not None:
        return bool(_chief_tribe_group_ids(user) & feature.tribe_group_ids)
    groups = TribeGroup.objects.filter(
        pk__in=feature.tribe_group_ids
    ).select_related("tribe")
    return any(_leads_group(user, group) for group in groups)


def _user_auth_group_ids(user) -> set[int]:
    ids = _memoized(
        user,
        "auth_group_ids",
        lambda: frozenset(user.groups.values_list("pk", flat=True)),
    )
    return set(ids)


def fleet_hidden_from(user, fleet) -> bool:
    """True for a members-only tribe group fleet, a private fleet, or a fleet
    outside a limited user's own groups, that this user may not see.

    Checked before any fleet-scoped feature (fleets.view, srp.submit), so
    neither the RESOURCE_MATCH scope nor a legacy permission can reveal it.
    """
    if fleet is None:
        return False
    if getattr(fleet, "invite_only", False):
        # Imported here: fleets helpers import this module.
        from fleets.helpers.private_visibility import (  # pylint: disable=import-outside-toplevel
            private_fleet_visible_to,
        )

        if not private_fleet_visible_to(user, fleet):
            return True
    # Imported here: fleets helpers import this module.
    from fleets.helpers.visibility import (  # pylint: disable=import-outside-toplevel
        outside_own_groups,
    )

    if outside_own_groups(user, fleet):
        return True
    if not getattr(fleet, "host_group_id", None):
        return False
    # Imported here: tribes.helpers imports this module.
    from tribes.helpers.publishing import (  # pylint: disable=import-outside-toplevel
        fleet_visible_to,
    )

    return not fleet_visible_to(user, fleet)


def _evaluate_resource_match(feature: _FeatureSnapshot, user, fleet) -> bool:
    if fleet is None:
        return _evaluate_affiliation(feature, user)
    if _evaluate_affiliation(feature, user):
        # An allied fleet's audience is its campaign's (effective_audience).
        audience = getattr(fleet, "effective_audience", fleet.audience)
        audience_group_ids = (
            set(audience.groups.values_list("pk", flat=True))
            if audience is not None
            else set()
        )
        if not audience_group_ids:
            return True
        user_group_ids = _user_auth_group_ids(user)
        if audience_group_ids & user_group_ids:
            return True
        affiliation = user_affiliation(user)
        if affiliation and affiliation.group_id in audience_group_ids:
            return True
    return False


def fleet_audience_q(user) -> Q:
    """Filter for fleet lists: the fleets whose audience lets ``user`` see
    them, as ``can_use_feature(user, "fleets.view", fleet=...)`` decides one
    fleet at a time (``_evaluate_resource_match``, then the legacy fallback).

    For a pilot who already passed the page-level ``fleets.view`` check.
    A fleet with no audience, or an audience with no auth groups, is open;
    otherwise the pilot needs one of the audience's groups, directly or
    through their affiliation's group. Holding the feature's legacy
    permission lifts the audience check, as it does on the detail endpoint.
    The detail endpoint only checks audiences while ``fleets.view`` has the
    RESOURCE_MATCH scope, so under any other scope this filters nothing.
    Host group and private fleets are filtered by ``visible_fleets_q``.
    An allied fleet (``ally_fleet``) is checked against its campaign's
    ``ally_fleet_audience`` instead of its own (empty) audience.
    """
    # Imported here: the fleets app imports this module, so a top-level
    # import of fleets.models would be circular.
    from fleets.models import (  # pylint: disable=import-outside-toplevel
        EveFleetAudience,
    )

    if user.is_superuser:
        return Q()
    feature = _get_feature("fleets.view")
    if feature is None or feature.scope != FeatureScope.RESOURCE_MATCH:
        return Q()
    if _has_legacy_permission(user, feature.legacy_permission):
        return Q()

    group_ids = _user_auth_group_ids(user)
    affiliation = user_affiliation(user)
    if affiliation is not None:
        group_ids.add(affiliation.group_id)

    def open_to_user(audience_field: str) -> Q:
        groups = EveFleetAudience.groups.through.objects.filter(
            evefleetaudience_id=OuterRef(audience_field)
        )
        return (
            Q(**{f"{audience_field}__isnull": True})
            | ~Q(Exists(groups))
            | Q(Exists(groups.filter(group_id__in=group_ids)))
        )

    return (Q(ally_fleet=False) & open_to_user("audience")) | (
        Q(ally_fleet=True) & open_to_user("campaign__ally_fleet_audience")
    )


def _evaluate_characters(feature: _FeatureSnapshot, user) -> bool:
    """One of the user's characters was added, or the feature was opened to
    their affiliation."""
    if feature.affiliation_ids and _evaluate_affiliation(feature, user):
        return True
    codes = _memoized(
        user,
        "added_character_codes",
        lambda: frozenset(
            FeatureCharacter.objects.filter(
                character_id__in=EveCharacter.objects.filter(user=user).values(
                    "character_id"
                )
            ).values_list("code", flat=True)
        ),
    )
    return feature.code in codes


def _evaluate_auth_group(feature: _FeatureSnapshot, user) -> bool:
    if not feature.auth_group_ids:
        return False
    return bool(_user_auth_group_ids(user) & feature.auth_group_ids)


def _evaluate_staff(feature: _FeatureSnapshot, user) -> bool:
    staff_perm = feature.staff_permission or feature.legacy_permission
    return _has_legacy_permission(user, staff_perm)


def _evaluate_scope(
    feature: _FeatureSnapshot,
    user,
    *,
    tribe=None,
    tribe_group=None,
    fleet=None,
) -> bool:
    scope = feature.scope
    if scope == FeatureScope.AFFILIATION:
        return _evaluate_affiliation(feature, user)
    if scope == FeatureScope.TRIBE_MEMBERSHIP:
        return _evaluate_tribe_membership(
            feature, user, tribe_group=tribe_group
        )
    if scope == FeatureScope.TRIBE_GROUP_TARGET:
        return _evaluate_tribe_group_target(feature, user, tribe_group)
    if scope == FeatureScope.TRIBE_CHIEF:
        return _evaluate_tribe_chief(
            feature, user, tribe=tribe, tribe_group=tribe_group
        )
    if scope == FeatureScope.RESOURCE_MATCH:
        return _evaluate_resource_match(feature, user, fleet)
    if scope == FeatureScope.AUTH_GROUP:
        return _evaluate_auth_group(feature, user)
    if scope == FeatureScope.CHARACTERS:
        return _evaluate_characters(feature, user)
    if scope == FeatureScope.STAFF:
        return _evaluate_staff(feature, user)
    return False


def can_use_feature(
    user,
    code: str,
    *,
    tribe=None,
    tribe_group=None,
    fleet=None,
    allow_legacy: bool = True,
    ignore_switch: bool = False,
) -> bool:
    """Return True if the user may use the named feature.

    ``ignore_switch`` answers as if the feature were on: for deciding who
    keeps what they already have, which pausing the feature must not end.
    """
    if user is None or isinstance(user, AnonymousUser):
        return False
    if not user.is_active:
        return False
    if user.is_superuser:
        return True
    if fleet_hidden_from(user, fleet):
        return False

    feature = _get_feature(code, ignore_switch=ignore_switch)
    if feature is None:
        if allow_legacy:
            definition = FEATURE_DEFINITIONS.get(code)
            if definition and definition.legacy_permission:
                return _has_legacy_permission(
                    user, definition.legacy_permission
                )
        return False

    legacy_permission = feature.legacy_permission
    if _community_status_blocks_scope(feature, user):
        if allow_legacy and legacy_permission:
            return _has_legacy_permission(user, legacy_permission)
        return False

    if _evaluate_scope(
        feature,
        user,
        tribe=tribe,
        tribe_group=tribe_group,
        fleet=fleet,
    ):
        return True

    if allow_legacy and legacy_permission:
        return _has_legacy_permission(user, legacy_permission)
    return False


def users_with_affiliation(code: str, user_ids) -> set[int]:
    """The ones of these users an affiliation feature is open to, in one
    query. Use it to pick who hears about something; a request still checks
    its own user with can_use_feature, which also knows old permissions."""
    feature = _get_feature(code)
    if feature is None or feature.scope != FeatureScope.AFFILIATION:
        return set()
    return set(
        User.objects.filter(pk__in=user_ids, is_active=True)
        .exclude(
            is_superuser=False,
            community_status__status__in=feature.deny_community_statuses,
        )
        .filter(
            Q(is_superuser=True)
            | Q(
                Exists(
                    UserAffiliation.objects.filter(
                        user=OuterRef("pk"),
                        affiliation_id__in=feature.affiliation_ids,
                    )
                )
            )
        )
        .values_list("pk", flat=True)
    )


def feature_denial_reason(
    user, code: str, *, tribe=None, tribe_group=None, fleet=None
) -> str:
    """Why ``user`` may not use ``code``, for a pilot-facing message.

    Call it after ``can_use_feature`` said no, with the same resource
    context. The first matching cause wins:

    - ``account_inactive``: the account is deactivated.
    - ``on_leave`` / ``alumni`` (the status itself): the feature is paused
      for that status and the pilot would have it otherwise. A pilot who
      would still be refused once active gets the reason below instead,
      so nobody is sent to their CEO for something that won't help.
    - ``affiliation``: an affiliation-scoped feature the pilot's
      affiliation (or lack of one) doesn't include.
    - ``not_eligible``: anything else (a tribe group, a chief seat, a
      permission, a fleet's audience).
    """
    if user is None or isinstance(user, AnonymousUser):
        return DENIAL_NOT_ELIGIBLE
    if not user.is_active:
        return DENIAL_ACCOUNT_INACTIVE
    feature = _get_feature(code)
    if feature is None:
        return DENIAL_NOT_ELIGIBLE
    status = user_community_status(user)
    if (
        status in UserCommunityStatus.AWAY_STATUSES
        and _community_status_blocks_scope(feature, user)
        and not fleet_hidden_from(user, fleet)
        and _evaluate_scope(
            feature, user, tribe=tribe, tribe_group=tribe_group, fleet=fleet
        )
    ):
        return status
    if feature.scope in (
        FeatureScope.AFFILIATION,
        FeatureScope.RESOURCE_MATCH,
    ) and not _evaluate_affiliation(feature, user):
        return DENIAL_AFFILIATION
    return DENIAL_NOT_ELIGIBLE


def feature_denied_body(user, code: str, **context) -> dict:
    """The 403 body for a feature ``user`` may not use. ``context`` is the
    resource (tribe, tribe_group, fleet) the check was made against."""
    return {
        "detail": FEATURE_DENIED_DETAIL,
        "feature": code,
        "reason": feature_denial_reason(user, code, **context),
    }


def require_feature(
    user,
    code: str,
    *,
    tribe=None,
    tribe_group=None,
    fleet=None,
    allow_legacy: bool = True,
) -> tuple[int, dict] | None:
    """Return None if allowed, else (403, body) for Ninja endpoints."""
    if can_use_feature(
        user,
        code,
        tribe=tribe,
        tribe_group=tribe_group,
        fleet=fleet,
        allow_legacy=allow_legacy,
    ):
        return None
    return 403, feature_denied_body(
        user, code, tribe=tribe, tribe_group=tribe_group, fleet=fleet
    )


COMMUNITY_FEATURE = "fleets.view"


def is_community_member(user, *, include_away: bool = False) -> bool:
    """Whether ``user`` has an affiliation that opens the community
    features (Alliance, Militia, Associate by default). With
    ``include_away`` a pilot on leave or an alumnus still counts."""
    if can_use_feature(user, COMMUNITY_FEATURE):
        return True
    if not include_away:
        return False
    if user is None or isinstance(user, AnonymousUser):
        return False
    if not user.is_active:
        return False
    feature = _get_feature(COMMUNITY_FEATURE)
    return bool(feature and _evaluate_affiliation(feature, user))


def community_denied(
    user, *, include_away: bool = False
) -> tuple[int, dict] | None:
    """None for a community member, else the 403 to return. Gate
    member-only reads with it: a login without an affiliation (and an
    anonymous caller) sees none of them."""
    if is_community_member(user, include_away=include_away):
        return None
    return 403, feature_denied_body(user, COMMUNITY_FEATURE)


def check_feature(request, code: str, **context):
    """Ninja helper: return error response tuple or None."""
    return require_feature(request.user, code, **context)


def get_user_feature_codes(user) -> list[str]:
    """Every registry feature code the user may use, with no resource context.

    The result matches calling ``can_use_feature(user, code)`` for each code;
    per-user lookups are just loaded once instead of once per feature. With
    no resource, ``resource_match`` falls back to affiliation,
    ``tribe_chief`` means chief of any wired group, and
    ``tribe_group_target`` never passes.
    """
    if user is None or isinstance(user, AnonymousUser):
        return []
    if not user.is_active:
        return []
    token = _batch_memo.set({"user_pk": user.pk})
    try:
        return [
            code
            for code in sorted(FEATURE_DEFINITIONS)
            if can_use_feature(user, code)
        ]
    finally:
        _batch_memo.reset(token)


# Site pages for these tribe-chief features still read the legacy
# permission list. A chief of a wired group, or of its tribe, may already
# use the API; listing the permission opens the page while
# FRONTEND_GATE_SOURCE is legacy.
_PROFILE_BRIDGE_CODES = frozenset({"freight.manage"})

# resource_match features whose site pages gate on the feature alone, which
# without a resource is the affiliation check. The Fleets pages open for a
# wired affiliation (Associate, ...) while FRONTEND_GATE_SOURCE is legacy;
# the fleet API still checks each fleet's audience.
_PROFILE_RESOURCE_MATCH_CODES = frozenset({"fleets.view"})


def _status_blocks(feature: _FeatureSnapshot, status: str | None) -> bool:
    return bool(status and status in feature.deny_community_statuses)


def _chief_bridged_permissions(user, status, features) -> set[str]:
    """Legacy permissions for tribe-chief features this user leads."""
    bridged = []
    for code in _PROFILE_BRIDGE_CODES:
        feature = features.get(code)
        if feature is None or not feature.legacy_permission:
            continue
        if feature.scope != FeatureScope.TRIBE_CHIEF:
            continue
        if _status_blocks(feature, status):
            continue
        bridged.append(feature)
    if not bridged:
        return set()
    chief_ids = _chief_tribe_group_ids(user)
    return {
        feature.legacy_permission
        for feature in bridged
        if chief_ids & feature.tribe_group_ids
    }


def legacy_permissions_for_profile(user) -> set[str]:
    """Permission strings the site profile should list for feature wiring.

    Astro gates pages on Django permission strings from
    ``user.get_all_permissions()``. Affiliation features such as
    ``campaigns.view`` do not assign those permissions on auth groups, so a
    wired member 403s on the page even though ``can_use_feature`` would
    allow the API. Return the feature's ``legacy_permission`` when
    affiliation scope passes (also for ``_PROFILE_RESOURCE_MATCH_CODES``,
    whose page check is the affiliation), and for ``_PROFILE_BRIDGE_CODES``
    when the user leads a wired tribe group.
    """
    if (
        user is None
        or isinstance(user, AnonymousUser)
        or not getattr(user, "is_active", False)
        or user.is_superuser
    ):
        return set()

    status = user_community_status(user)
    features = _load_feature_cache()
    granted: set[str] = set()
    affiliation = user_affiliation(user)
    if affiliation is not None:
        for feature in features.values():
            page_level = feature.scope == FeatureScope.AFFILIATION or (
                feature.scope == FeatureScope.RESOURCE_MATCH
                and feature.code in _PROFILE_RESOURCE_MATCH_CODES
            )
            if (
                not page_level
                or not feature.legacy_permission
                or _status_blocks(feature, status)
            ):
                continue
            if affiliation.pk in feature.affiliation_ids:
                granted.add(feature.legacy_permission)
    granted.update(_chief_bridged_permissions(user, status, features))
    return granted


def user_has_legacy_perm(user, perm: str) -> bool:
    """Active superuser or holder of a Django permission codename."""
    if user is None or isinstance(user, AnonymousUser):
        return False
    if not user.is_active:
        return False
    if user.is_superuser:
        return True
    return user.has_perm(perm)


def pilots_given_feature(code: str, among=None) -> set[int]:
    """User ids whose auth group or affiliation is wired to the feature, or
    who own a character added to it, in one query, for telling them about it.

    ``can_use_feature`` decides for one pilot; superusers pass it too. Tribe
    scopes aren't read here.
    """
    definition = FEATURE_DEFINITIONS[code]
    given = Q(useraffiliation__affiliation__pilotfeature__code=code)
    if definition.scope == FeatureScope.CHARACTERS:
        # Not the groups: can_use_feature ignores them for this scope.
        given |= Q(
            pk__in=EveCharacter.objects.filter(
                user__isnull=False,
                character_id__in=FeatureCharacter.objects.filter(
                    code=code
                ).values("character_id"),
            ).values("user_id")
        )
    else:
        given |= Q(groups__pilotfeature__code=code)
    users = User.objects.filter(given, is_active=True).exclude(
        community_status__status__in=definition.deny_community_statuses
    )
    if among is not None:
        users = users.filter(pk__in=among)
    return set(users.values_list("pk", flat=True))
