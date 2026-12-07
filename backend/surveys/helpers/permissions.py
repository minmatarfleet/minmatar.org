"""Leadership gate for survey management, wrapping the groups feature system."""

from groups.helpers.feature_access import can_use_feature

from surveys.constants import FEATURE_MANAGE, FEATURE_RESULTS_VIEW


def can_manage_surveys(user) -> bool:
    if user is None:
        return False
    if getattr(user, "is_superuser", False):
        return True
    return can_use_feature(user, FEATURE_MANAGE)


def require_manage(request):
    """Return (403, body) tuple for a Ninja endpoint, or None if allowed."""
    if can_manage_surveys(request.user):
        return None
    return 403, {"detail": "You do not have permission to manage surveys."}


def can_view_results(user) -> bool:
    """Survey managers read the results of the surveys they run (owner
    decision, 2026-12-07). ``surveys.results.view`` uses the same staff
    permission as ``surveys.manage``, so nobody else gains access."""
    if can_manage_surveys(user):
        return True
    return can_use_feature(user, FEATURE_RESULTS_VIEW)


def require_results_view(request):
    """Return (403, body) tuple for a Ninja endpoint, or None if allowed."""
    if can_view_results(request.user):
        return None
    return 403, {
        "detail": "You do not have permission to view survey results."
    }
