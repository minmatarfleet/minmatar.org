"""Who sees the market's ship contracts: Alliance and Associate pilots."""

from groups.helpers.feature_access import can_use_feature, require_feature

CONTRACTS_FEATURE = "market.contracts.view"


def can_see_contracts(user) -> bool:
    return can_use_feature(user, CONTRACTS_FEATURE)


def contracts_denied(user) -> tuple[int, dict] | None:
    """None for a pilot who may see them, else the 403 to return."""
    return require_feature(user, CONTRACTS_FEATURE)


def fit_lines_denied(user, lines) -> tuple[int, dict] | None:
    """The 403 for an order with fits on it: they are sold on contract."""
    if any(line.fitting_id for line in lines):
        return contracts_denied(user)
    return None
