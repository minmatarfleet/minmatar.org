"""Rebuild the stored snapshots the pages read."""

from __future__ import annotations

from django.contrib.auth.models import User

from achievements.constants import ROLE_FLEET_COMMAND
from achievements.helpers.deployments import all_deployments, deployment_parts
from achievements.helpers.roles import fleets_so_far, role_fleets
from achievements.models import (
    DeploymentTotals,
    PilotDeployment,
    PilotRoleCount,
)
from eveonline.helpers.db_sync import replace_with_bulk_create
from fleets.helpers.metrics import fleets_led_by_user


def refresh_deployments() -> int:
    """Rewrite each deployment's pilots. Returns how many stamps there are."""
    active = set(
        User.objects.filter(is_active=True).values_list("id", flat=True)
    )
    deployments = all_deployments()
    codes = [deployment.code for deployment in deployments]
    PilotDeployment.objects.exclude(deployment__in=codes).delete()
    DeploymentTotals.objects.exclude(deployment__in=codes).delete()
    stamps = 0
    for deployment in deployments:
        result = deployment_parts(deployment)
        if result is None:
            continue
        ranked, fleets = result
        rows = [
            PilotDeployment(
                deployment=deployment.code,
                user_id=user_id,
                days=len(part.days),
                fleets=len(part.fleets),
                kills=len(part.kills),
                rank=rank,
            )
            for rank, (user_id, part) in enumerate(
                (row for row in ranked if row[0] in active), start=1
            )
        ]
        replace_with_bulk_create(
            delete_queryset=PilotDeployment.objects.filter(
                deployment=deployment.code
            ),
            instances=rows,
        )
        DeploymentTotals.objects.update_or_create(
            deployment=deployment.code,
            defaults={"fleets": fleets, "pilots": len(rows)},
        )
        stamps += len(rows)
    return stamps


def refresh_roles() -> int:
    """Rewrite every pilot's fleets by role, and fleets led."""
    fleets = fleets_so_far()
    rows = [
        PilotRoleCount(user_id=user_id, role=role, fleets=len(fleet_ids))
        for user_id, roles in role_fleets(fleets).items()
        for role, fleet_ids in roles.items()
    ]
    rows += [
        PilotRoleCount(
            user_id=row["created_by_id"],
            role=ROLE_FLEET_COMMAND,
            fleets=row["fleet_count"],
        )
        for row in fleets_led_by_user(fleets)
    ]
    return replace_with_bulk_create(
        delete_queryset=PilotRoleCount.objects.all(), instances=rows
    )
