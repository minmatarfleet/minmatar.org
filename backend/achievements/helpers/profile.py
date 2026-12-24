"""Everything a pilot's achievements page shows, read from the snapshots."""

from __future__ import annotations

from achievements.constants import MILESTONES, WEEKLY_TOPS, paper_for
from achievements.helpers.deployments import (
    CAMPAIGN_STAMPS,
    Deployment,
    all_deployments,
)
from achievements.helpers.positions import is_fleet_commander, positions_for
from achievements.models import (
    DeploymentTotals,
    PilotDeployment,
    PilotRoleCount,
    WeeklyTop,
)
from campaigns.constants import CAMPAIGN_AWARDS
from campaigns.models import CampaignAward
from django.db.models import Count
from eveonline.models import EveCorporation
from groups.helpers.feature_access import is_community_member
from surveys.helpers.tenure import member_join_date


def _deployments(user, known: list[Deployment]) -> list[dict]:
    flown = {
        row.deployment: row
        for row in PilotDeployment.objects.filter(user=user)
    }
    pilots = dict(DeploymentTotals.objects.values_list("deployment", "pilots"))
    return [
        {
            "code": deployment.code,
            "name": deployment.name,
            "days": flown[deployment.code].days,
            "rank": flown[deployment.code].rank,
            "pilots": pilots.get(deployment.code, 0),
        }
        for deployment in known
        if deployment.code in flown
    ]


def _awards(user, known: list[Deployment]) -> list[dict]:
    codes = [code for code, _, _ in CAMPAIGN_AWARDS]
    names = {deployment.code: deployment.name for deployment in known}
    awards = CampaignAward.objects.filter(
        user=user, scope="campaign", code__in=codes
    ).select_related("campaign")
    rows = [
        {
            "code": award.code,
            "label": award.label,
            "deployment": stamp,
            "deployment_name": names[stamp],
        }
        for award in awards
        if (stamp := CAMPAIGN_STAMPS.get(award.campaign.slug)) in names
    ]
    return sorted(rows, key=lambda row: codes.index(row["code"]))


def _roles(user) -> list[dict]:
    fleets = dict(
        PilotRoleCount.objects.filter(user=user).values_list("role", "fleets")
    )
    return [
        {
            "role": role,
            "fleets": fleets[role],
            "paper": paper_for(role, fleets[role]),
        }
        for role in MILESTONES
        if fleets.get(role)
    ]


def _weekly_tops(user) -> list[dict]:
    wins = dict(
        WeeklyTop.objects.filter(user=user)
        .order_by()
        .values("code")
        .annotate(wins=Count("id"))
        .values_list("code", "wins")
    )
    return [
        {"code": code, "wins": wins[code]}
        for code in WEEKLY_TOPS
        if wins.get(code)
    ]


def _corporation(character) -> dict | None:
    if character is None or not character.corporation_id:
        return None
    name = (
        EveCorporation.objects.filter(corporation_id=character.corporation_id)
        .values_list("name", flat=True)
        .first()
    )
    if not name:
        return None
    return {"corporation_id": character.corporation_id, "name": name}


def pilot_profile(user, character) -> dict:
    known = all_deployments()
    current = next((row for row in known if row.is_current), None)
    return {
        "character_id": character.character_id if character else None,
        "character_name": character.character_name if character else "",
        "corporation": _corporation(character),
        # The lookup falls back to when they signed up, which says nothing
        # about somebody who never joined.
        "since": (
            member_join_date(user)
            if is_community_member(user, include_away=True)
            else None
        ),
        "positions": positions_for(user),
        "is_fleet_commander": is_fleet_commander(user),
        "deployments": _deployments(user, known),
        "awards": _awards(user, known),
        "roles": _roles(user),
        "weekly_tops": _weekly_tops(user),
        "current_deployment": (
            {"code": current.code, "name": current.name} if current else None
        ),
    }
