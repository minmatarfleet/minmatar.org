"""Upcoming fleets to scout for, and a Recon pilot, for the scouting specs
(#3871).

Nothing is asked for on fleet 3795; Recon has reported on 3796. Earlier
fleets counted the capitals of "E2E Hostiles" (seed_capital_intel), and 4246
can ask for them again. ESI isn't
there in the browser tests, so a pasted Local can't be sorted into sides:
these reports are. The alliances are real, for their logos; the pilots and
the counts are invented.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from discord.models import DiscordUser
from eveonline.helpers.characters import set_primary_character
from eveonline.models import EveCharacter, EveCorporation, EveLocation
from fleets.models import (
    EveFleet,
    EveFleetScoutReport,
    EveFleetScoutRequest,
)
from groups.tasks import update_affiliation
from intel.services.systems import resolve_system
from tech import testdata
from tribes.models import TribeGroup, TribeGroupMembership

NOTHING_ASKED, REPORTED, CAPITALS = 3795, 3796, 4246
CAPITAL_ALLIANCE_ID = 99000901
SCOUT_ID = 3871
FRATERNITY = {"kind": "alliance", "id": 99003581, "name": "Fraternity."}
INITIATIVE = {"kind": "alliance", "id": 1900696668, "name": "The Initiative."}


def _scout(corp: EveCorporation) -> User:
    user = User.objects.create(id=SCOUT_ID, username="ReconPilot")
    DiscordUser.objects.create(
        id=900000000000000000 + user.id, user=user, discord_tag="ReconPilot#0"
    )
    character = EveCharacter.objects.create(
        character_id=123871, character_name="Recon Pilot"
    )
    testdata.setup_char(character, corp, user)
    character.save()
    set_primary_character(user, character)
    update_affiliation(user.id)
    TribeGroupMembership.objects.create(
        user=user,
        tribe_group=TribeGroup.objects.get(code="intel.scouts"),
        status=TribeGroupMembership.STATUS_ACTIVE,
    )
    return user


def _fleet(fleet_id: int, objective: str, fc: User) -> EveFleet:
    source = EveFleet.objects.get(id=124)
    system_id, name = resolve_system("Amamake")
    location, _ = EveLocation.objects.get_or_create(
        location_id=3871,
        defaults={
            "location_name": "Amamake - Forward staging",
            "short_name": "Forward staging",
            "solar_system_id": system_id,
            "solar_system_name": name,
        },
    )
    return EveFleet.objects.create(
        id=fleet_id,
        type="strategic",
        objective=objective,
        description="Hold the Fortizar until the timer runs out.",
        start_time=timezone.now() + timedelta(hours=2),
        created_by=fc,
        audience=source.audience,
        location=location,
        disable_motd=True,
    )


def _report(request, scout, minutes_ago, system, hostiles, **fields):
    """``hostiles``: each group with its count."""
    hostile = sum(count for _, count in hostiles)
    others = 0 if request.alliance_id else 5
    system_id, name = resolve_system(system)
    report = EveFleetScoutReport.objects.create(
        request=request,
        user=scout,
        solar_system_id=system_id,
        system_name=name,
        pilots=hostile + others,
        hostile=hostile,
        neutral=min(others, 2),
        friendly=max(others - 2, 0),
        groups=[{**group, "count": count} for group, count in hostiles],
        alliances={str(group["id"]): count for group, count in hostiles},
        characters=[
            {
                "id": None,
                "name": f"{group['name']} pilot {number + 1}",
                "group": group["name"],
                "standing": "hostile",
            }
            for group, count in hostiles
            for number in range(count)
        ],
        **fields,
    )
    EveFleetScoutReport.objects.filter(pk=report.pk).update(
        created_at=timezone.now() - timedelta(minutes=minutes_ago)
    )


def _count_capitals(fc: User, scout: User) -> None:
    """Two fleets of other days, each with its count."""
    now = timezone.now()
    for fleet_id, days, name, pilots in (
        (42461, 9, "Clear the Siseide plex", 2),
        (42462, 3, "Auga gate camp", 3),
    ):
        fleet = _fleet(fleet_id, name, fc)
        at = now - timedelta(days=days)
        EveFleet.objects.filter(pk=fleet_id).update(
            status="complete", start_time=at
        )
        system_id, system = resolve_system("Siseide")
        report = EveFleetScoutReport.objects.create(
            request=EveFleetScoutRequest.objects.create(
                eve_fleet=fleet,
                name="E2E Hostiles",
                alliance_id=CAPITAL_ALLIANCE_ID,
                count_capitals=True,
                created_by=fc,
                taken_by=scout,
            ),
            user=scout,
            solar_system_id=system_id,
            system_name=system,
            pilots=40,
            hostile=40,
            capitals=[
                {
                    "id": 95000001 + index,
                    "name": f"Capital pilot {index + 1}",
                    "group": "Hostile Heavy Industries",
                    "hulls": [485, 547] if index else [30],
                }
                for index in range(pilots)
            ],
            capitals_active=12,
        )
        EveFleetScoutReport.objects.filter(pk=report.pk).update(created_at=at)


def seed_scouting(fc: User, corp: EveCorporation) -> User:
    """After the FC joined Fleet Commanders. Returns the Recon pilot."""
    scout = _scout(corp)
    _fleet(NOTHING_ASKED, "Scout the Fortizar", fc)
    _fleet(CAPITALS, "Hold the Siseide Fortizar", fc)
    _count_capitals(fc, scout)
    fleet = _fleet(REPORTED, "Hold the Fortizar", fc)

    def watch(name: str, taken: bool = True, **target):
        return EveFleetScoutRequest.objects.create(
            eve_fleet=fleet,
            name=name,
            created_by=fc,
            taken_by=scout if taken else None,
            active_at=timezone.now() if taken else None,
            **target,
        )

    siseide = watch("Siseide", solar_system_id=resolve_system("Siseide")[0])
    _report(siseide, scout, 34, "Siseide", [(FRATERNITY, 20)])
    _report(
        siseide,
        scout,
        4,
        "Siseide",
        [(FRATERNITY, 41), (INITIATIVE, 12)],
        note="Most of them are docked in the Fortizar.",
    )
    watch("Fraternity.", alliance_id=FRATERNITY["id"])
    watch("Auga", taken=False, solar_system_id=resolve_system("Auga")[0])
    return scout
