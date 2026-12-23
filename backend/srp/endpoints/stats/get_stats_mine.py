"""GET mine — what SRP has paid the caller, beside the average pilot."""

from pydantic import BaseModel

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from onboarding.srp_gate import require_current_srp_onboarding
from srp.stats import pilot_totals

PATH = "mine"
METHOD = "get"


class SrpPilotTotals(BaseModel):
    paid: int
    # Claims, not ISK.
    approved: int
    rejected: int
    # Over pilots with a decided claim in the period; null with too few.
    average_paid: int | None
    # The share of the other pilots paid less; null for a pilot not paid.
    more_than_percent: int | None


class SrpStatsMineResponse(BaseModel):
    recent: SrpPilotTotals
    all_time: SrpPilotTotals


ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {200: SrpStatsMineResponse, 403: ErrorResponse},
    "description": (
        "What SRP paid the caller in the last 90 days (recent) and all "
        "time, their decided claims, and the average pilot who uses SRP."
    ),
}


def get_srp_stats_mine(request):
    denied = require_feature(
        request.user, "srp.resolve"
    ) or require_current_srp_onboarding(request)
    if denied:
        return denied
    return pilot_totals(request.user)
