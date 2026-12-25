"""Who may open the Assets pages. Every endpoint asks here first."""

from groups.helpers.feature_access import can_use_feature, feature_denied_body

# Opens the whole feature, and starts with nobody on it: only superusers.
FEATURE = "idle_assets.view"


def denied(user):
    """None for a pilot who may open Assets, else the 403."""
    if can_use_feature(user, FEATURE):
        return None
    return 403, feature_denied_body(user, FEATURE)
