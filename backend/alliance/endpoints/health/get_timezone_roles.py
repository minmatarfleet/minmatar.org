"""GET /api/alliance/health/timezone-roles — the bracket Discord roles.

Read-only: ``timezones.discord_roles`` creates one group per bracket and
keeps its members in step with PilotTimezone (docs/timezones.md), so
there is nothing to map by hand (#3003).
"""

from collections import Counter

from django.contrib.auth.models import User
from django.db.models import Count

from alliance.endpoints.health.helpers import require_health_view
from alliance.endpoints.health.schemas import (
    HealthTimezoneRole,
    HealthTimezoneRolesResponse,
)
from app.errors import ErrorResponse
from authentication import AuthBearer
from discord.models import DiscordRole
from timezones.brackets import BRACKETS
from timezones.models import PilotTimezone, TimezoneRole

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
    groups = dict(TimezoneRole.objects.values_list("code", "group_id"))
    role_names = dict(
        DiscordRole.objects.filter(group_id__in=groups.values()).values_list(
            "group_id", "name"
        )
    )
    holders = dict(
        User.groups.through.objects.filter(group_id__in=groups.values())
        .values("group_id")
        .annotate(n=Count("id"))
        .values_list("group_id", "n")
    )
    expected: Counter = Counter()
    for brackets in PilotTimezone.objects.filter(eligible=True).values_list(
        "brackets", flat=True
    ):
        expected.update(set(brackets or []))
    return HealthTimezoneRolesResponse(
        roles=[
            HealthTimezoneRole(
                code=bracket.code,
                description=bracket.description,
                discord_role=role_names.get(groups.get(bracket.code)),
                holders=holders.get(groups.get(bracket.code), 0),
                expected=expected[bracket.code],
            )
            for bracket in BRACKETS
        ]
    )
