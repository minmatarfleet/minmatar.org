"""Seats of a fleet and the pilots who could fill them (#4201).

A fleet in four days that needs 17 battleships, 2 interdictors and 6
logistics, and 30 pilots of ours with a Typhoon, some with a Sabre too: from
one who flew every fleet at that time to one who never did, one who turned
fleet invites off and one signed up. A second fleet has no seats yet.

They stay out of what other tests count: the fleets' audience is hidden, so
only Strategic FCs have them on the Fleet Schedule, and the pilots are in
Cinder Vanguard under names no search for "Pilot" finds.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCorporation,
)
from eveonline.helpers.characters import set_primary_character
from fleets.models import (
    EveFleet,
    EveFleetAudience,
    EveFleetComing,
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetInvite,
    EveFleetInviteWave,
    EveFleetShipTarget,
)
from fleets.helpers.private_fleets import stop_fleet_invites
from idle_assets.models import HullUse
from tech import testdata

from ._corporation_applying import ASKING_CORPORATION_ID

SEATS, NO_SEATS = 4201, 4202
TYPHOON, SABRE, GUARDIAN = 644, 22456, 11987
PILOTS = 30
FIRST_USER = 420100
PAST_FLEETS = 16


def seed_fleet_seats(admin: User):
    corp = EveCorporation.objects.get(corporation_id=ASKING_CORPORATION_ID)
    source = EveFleet.objects.get(id=124)
    start = timezone.now().replace(
        hour=19, minute=0, second=0, microsecond=0
    ) + timedelta(days=4)
    audience = EveFleetAudience.objects.create(name="Roams", hidden=True)
    audience.groups.set(source.audience.groups.all())
    fields = {
        "created_by": admin,
        "audience": audience,
        "location": source.location,
        "disable_motd": True,
        "type": "strategic",
    }
    fleet = EveFleet.objects.create(
        id=SEATS, objective="Saturday roam", start_time=start, **fields
    )
    EveFleet.objects.create(
        id=NO_SEATS,
        objective="Sunday roam",
        start_time=start + timedelta(days=1),
        **fields,
    )
    for name, count, type_id in (
        ("Battleship", 17, TYPHOON),
        ("Interdictor", 2, SABRE),
        ("Logistics", 6, GUARDIAN),
    ):
        EveFleetShipTarget.objects.create(
            eve_fleet=fleet, name=name, target=count, ship_type_ids=[type_id]
        )

    pilots = [_pilot(index, corp, source.location) for index in range(PILOTS)]
    for number in range(PAST_FLEETS):
        # The first pilot flew all of them, the last ones none.
        _flown(
            fields,
            SEATS + 100 + number,
            start - timedelta(days=5 + number),
            pilots,
            joined=max(1, PILOTS - 2 - number * 2),
        )
    stop_fleet_invites(pilots[4])
    EveFleetComing.objects.create(eve_fleet=fleet, user=pilots[5])


def _pilot(index: int, corp, formup) -> User:
    user = User.objects.create(
        id=FIRST_USER + index, username=f"seat_pilot_{index}"
    )
    character = EveCharacter.objects.create(
        character_id=2114200000 + index,
        character_name=f"Seat Flyer {index + 1:02}",
    )
    testdata.setup_char(character, corp, user)
    character.save()
    set_primary_character(user, character)
    for type_id, name in (
        (TYPHOON, "Typhoon"),
        *([(SABRE, "Sabre")] if index < 6 else []),
    ):
        at_formup = index % 3 != 2
        EveCharacterAsset.objects.create(
            character=character,
            type_id=type_id,
            type_name=name,
            item_id=4201000000 + index * 10 + (type_id == SABRE),
            location_id=formup.location_id if at_formup else 60004588,
            location_name=(
                formup.location_name
                if at_formup
                else "Rens VI - Moon 8 - Brutor Tribe Treasury"
            ),
            updated=timezone.now(),
        )
        HullUse.objects.create(
            user=user,
            type_id=type_id,
            last_used=(
                timezone.now() - timedelta(days=1 + index)
                if index < 25
                else None
            ),
            can_fly=True,
        )
    return user


def _flown(fields: dict, fleet_id: int, start, invited, *, joined: int):
    """A fleet that is over: who was invited, and the first ones, who came.
    The chance of coming is worked out from these."""
    fleet = EveFleet.objects.create(
        id=fleet_id,
        objective="Earlier roam",
        start_time=start,
        status="complete",
        **fields,
    )
    instance = EveFleetInstance.objects.create(
        id=fleet_id, eve_fleet=fleet, end_time=start + timedelta(hours=2)
    )
    wave = EveFleetInviteWave.objects.create(
        eve_fleet=fleet, number=1, sent_by=fleet.created_by, finished_at=start
    )
    EveFleetInvite.objects.bulk_create(
        EveFleetInvite(eve_fleet=fleet, user=user, wave=wave)
        for user in invited
    )
    EveFleetInvite.objects.filter(eve_fleet=fleet).update(
        created_at=start - timedelta(days=8)
    )
    for user in invited[:joined]:
        character = user.eveplayer.primary_character
        EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character.character_id,
            character_name=character.character_name,
            ship_type_id=TYPHOON,
            ship_name="Typhoon",
            solar_system_id=30002510,
            solar_system_name="Rens",
            squad_id=1,
            wing_id=1,
        )
