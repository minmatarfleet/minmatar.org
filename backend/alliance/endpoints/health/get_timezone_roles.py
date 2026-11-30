"""GET /api/alliance/health/timezone-roles — the bracket Discord roles.

Read-only: ``timezones.discord_roles`` creates one group per bracket and
keeps its members in step with PilotTimezone (docs/timezones.md), so
there is nothing to map by hand (#3003).
"""

from alliance.endpoints.health.helpers import require_health_view
from alliance.endpoints.health.schemas import (
    HealthTimezoneRole,
    HealthTimezoneRolesResponse,
)
from app.errors import ErrorResponse
from authentication import AuthBearer
from discord.models import DiscordRole
from timezones.brackets import BRACKETS
from timezones.discord_roles import role_coverage

PATH = "timezone-roles"
METHOD = "get"

ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: HealthTimezoneRolesResponse,
        403: ErrorResponse,
    },
}


def get_health_timezone_roles(request):
    denied = require_health_view(request.user)
    if denied:
        return denied
    # Counts are alliance-wide for every health viewer, a corporation's
    # CEO included: aggregates only, no pilot is named.
    coverage = role_coverage()
    role_names = dict(
        DiscordRole.objects.filter(
            group_id__in=[c.group_id for c in coverage.values() if c.group_id]
        ).values_list("group_id", "name")
    )
    return HealthTimezoneRolesResponse(
        roles=[
            HealthTimezoneRole(
                code=bracket.code,
                description=bracket.description,
                discord_role=role_names.get(coverage[bracket.code].group_id),
                holders=len(coverage[bracket.code].holders),
                expected=len(coverage[bracket.code].expected),
                missing=len(coverage[bracket.code].missing),
                extra=len(coverage[bracket.code].extra),
            )
            for bracket in BRACKETS
        ]
    )
