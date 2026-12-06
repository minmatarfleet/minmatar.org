"""Permission helpers for freight admin custom views."""

from django.core.exceptions import PermissionDenied

from groups.helpers.feature_access import (
    can_use_feature,
    user_has_legacy_perm,
)
from universe.access import is_alliance_member

VIEW_FREIGHT_LOCATIONS = "freight.view_evefreightroute"


def can_view_shadow_contracts(user) -> bool:
    return bool(
        getattr(user, "is_active", False)
        and (user.is_superuser or is_alliance_member(user))
    )


# The Freighters group: every open contract, to work the queue in order.
VIEW_ALL_CONTRACTS_FEATURE = "freight.contracts.view_all"
FREIGHT_MANAGE_FEATURE = "freight.manage"


def can_view_all_contracts(user) -> bool:
    """Haulers and freight managers see every open contract.

    Everyone else sees only the contracts their own characters issued.
    """
    return can_use_feature(
        user, VIEW_ALL_CONTRACTS_FEATURE
    ) or can_use_feature(user, FREIGHT_MANAGE_FEATURE)


def can_view_reward_check(user) -> bool:
    """Whether each contract's reward-vs-quote check is shown.

    The people who see every contract (haulers, freight managers,
    superusers) and holders of the freight locations view permission.
    """
    return can_view_all_contracts(user) or user_has_legacy_perm(
        user, VIEW_FREIGHT_LOCATIONS
    )


def user_has_perm(user, perm: str) -> bool:
    return user_has_legacy_perm(user, perm)


def require_view_perm(user, perm: str) -> None:
    if not user_has_perm(user, perm):
        raise PermissionDenied


def index_link_perms(user, *, view_perm: str) -> dict[str, bool]:
    can_view = user_has_perm(user, view_perm)
    return {
        "add": False,
        "change": False,
        "delete": False,
        "view": can_view,
    }
