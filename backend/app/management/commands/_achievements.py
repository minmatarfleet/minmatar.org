"""Stamps for the achievements specs (#3869).

The admin has every kind of stamp, the member a few, and nobody else any, so
the joiner sees how to earn the first one. Deployments are the ones written
in achievements/helpers/deployments.py. The numbers are invented.
"""

from datetime import date, timedelta

from django.contrib.auth.models import User

from achievements.models import (
    DeploymentTotals,
    PilotDeployment,
    PilotRoleCount,
    WeeklyTop,
)

# deployment: ((days, fleets, kills, rank) of the admin, then of the member)
DEPLOYMENTS = {
    "siege-of-auga": ((5, 8, 41, 2), (3, 2, 6, 7)),
    "etherium-reach": ((61, 44, 212, 14), (2, 1, 0, 60)),
    "providence-1st-war": ((104, 71, 388, 3), None),
    "scalding-pass": ((12, 9, 20, 31), None),
}
ROLES = {
    "fleet-command": (52, 0),
    "damage": (240, 6),
    "logi": (28, 1),
    "support": (104, 0),
    "disruption": (12, 0),
    "capacitor": (1, 0),
    "ewar": (4, 0),
}
WINS = {"solo": 3, "fleet": 1, "fc": 12}


def seed_achievements(admin: User, member: User):
    for deployment, records in DEPLOYMENTS.items():
        DeploymentTotals.objects.create(
            deployment=deployment, fleets=96, pilots=200
        )
        for user, record in zip((admin, member), records):
            if record is None:
                continue
            days, fleets, kills, rank = record
            PilotDeployment.objects.create(
                deployment=deployment,
                user=user,
                days=days,
                fleets=fleets,
                kills=kills,
                rank=rank,
            )
    for role, counts in ROLES.items():
        for user, fleets in zip((admin, member), counts):
            if fleets:
                PilotRoleCount.objects.create(
                    user=user, role=role, fleets=fleets
                )
    for code, wins in WINS.items():
        for week in range(wins):
            WeeklyTop.objects.create(
                code=code,
                week_start=date(2026, 9, 3) - timedelta(weeks=week),
                user=admin,
                value=10,
            )
