"""Finished fleets with ship losses, for the SRP claim specs (#3788).

The member lost a Guardian on fleet 3788, three ships on 3789, and has a claim
in every state on 3790. Two other pilots' claims on 3788 wait for its FC (the
admin) and the SRP team. Everything here is invented.
"""

from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from eveonline.models import EveCharacter
from feed.models import FeedKillmail
from fleets.models import (
    EveFleet,
    EveFleetFitting,
    EveFleetInstance,
    EveFleetInstanceMember,
)
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)
from onboarding.seed import ensure_onboarding_programs
from srp.models import (
    EveFleetShipReimbursement,
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)
from users.helpers import add_user_permission

ONE_LOSS, THREE_LOSSES, EVERY_ANSWER = 3788, 3789, 3790
AMAMAKE = 30002537
GUARDIAN, DAMNATION, TEMPEST_FI = 11987, 22474, 17732
DEVOTER, HUGINN, SLASHER = 12017, 11961, 585
CLAYMORE, EOS = 22468, 22442
MEMBRANE, PLATE, REPAIRER, DAMAGE_CONTROL = 11269, 20353, 26912, 2046

# Type: (name, group, category, what SRP pays). As in the SDE.
TYPES = {
    GUARDIAN: ("Guardian", 832, 6, 300_000_000),
    DAMNATION: ("Damnation", 540, 6, 475_000_000),
    TEMPEST_FI: ("Tempest Fleet Issue", 27, 6, 325_000_000),
    DEVOTER: ("Devoter", 894, 6, 425_000_000),
    HUGINN: ("Huginn", 906, 6, 200_000_000),
    CLAYMORE: ("Claymore", 540, 6, 325_000_000),
    EOS: ("Eos", 540, 6, 550_000_000),
    SLASHER: ("Slasher", 25, 6, 0),
    MEMBRANE: ("Multispectrum Energized Membrane II", 326, 7, None),
    PLATE: ("1600mm Steel Plates II", 329, 7, None),
    REPAIRER: ("Large Remote Armor Repairer II", 325, 7, None),
    DAMAGE_CONTROL: ("Damage Control I", 60, 7, None),
}
# The classes decide each ship's fleet role on the SRP page.
SHIP_CLASSES = {
    25: "Frigate",
    27: "Battleship",
    540: "Command Ship",
    832: "Logistics",
    894: "Heavy Interdiction Cruiser",
    906: "Combat Recon Ship",
}
FIT = """[Guardian, Guardian]
Multispectrum Energized Membrane II
1600mm Steel Plates II

Large Remote Armor Repairer II
"""
# The Guardian the member lost: a Damage Control where the membrane goes.
FLOWN = [(DAMAGE_CONTROL, 11), (PLATE, 12), (REPAIRER, 27)]


def _seed_types():
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import (
        EveCategory,
        EveConstellation,
        EveGroup,
        EveRegion,
        EveSolarSystem,
        EveType,
    )

    region, _ = EveRegion.objects.get_or_create(
        id=10000042, defaults={"name": "Metropolis"}
    )
    constellation, _ = EveConstellation.objects.get_or_create(
        id=20000372, defaults={"name": "Hed", "eve_region": region}
    )
    EveSolarSystem.objects.get_or_create(
        id=AMAMAKE,
        defaults={
            "name": "Amamake",
            "eve_constellation": constellation,
            "security_status": 0.4,
        },
    )

    for type_id, (name, group_id, category_id, amount) in TYPES.items():
        category, _ = EveCategory.objects.get_or_create(
            id=category_id,
            defaults={"name": str(category_id), "published": True},
        )
        group, _ = EveGroup.objects.get_or_create(
            id=group_id,
            defaults={
                "name": SHIP_CLASSES.get(group_id, str(group_id)),
                "published": True,
                "eve_category": category,
            },
        )
        EveType.objects.get_or_create(
            id=type_id,
            defaults={"name": name, "published": True, "eve_group": group},
        )
        if amount is not None:
            program, _ = ShipReimbursementProgram.objects.get_or_create(
                eve_type_id=type_id
            )
            ShipReimbursementProgramAmount.objects.create(
                program=program, srp_value=amount
            )


def _fleet(
    fleet_id: int, objective: str, days_ago: int, pilots: list[EveCharacter]
) -> datetime:
    """A finished fleet of 2 hours 10 these pilots were in; its start."""
    source = EveFleet.objects.get(id=124)
    start = timezone.now().replace(
        minute=0, second=0, microsecond=0
    ) - timedelta(days=days_ago)
    end = start + timedelta(hours=2, minutes=10)
    fleet = EveFleet.objects.create(
        id=fleet_id,
        type="strategic",
        objective=objective,
        description="Hold the ihub until the timer runs out.",
        start_time=start,
        created_by=source.created_by,
        audience=source.audience,
        location=source.location,
        status="complete",
        disable_motd=True,
    )
    instance = EveFleetInstance.objects.create(id=fleet_id, eve_fleet=fleet)
    EveFleetInstance.objects.filter(id=fleet_id).update(
        start_time=start, end_time=end
    )
    for pilot in pilots:
        member = EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=pilot.character_id,
            character_name=pilot.character_name,
            ship_type_id=GUARDIAN,
            ship_name="Guardian",
            solar_system_id=AMAMAKE,
            solar_system_name="Amamake",
            wing_id=1,
            squad_id=1,
        )
        EveFleetInstanceMember.objects.filter(pk=member.pk).update(
            join_time=start, created_at=start, updated_at=end
        )
    return start


def _loss(
    killmail_id: int, pilot: EveCharacter, ship: int, at: datetime, items=()
):
    FeedKillmail.objects.create(
        killmail_id=killmail_id,
        hash=f"{killmail_id:040x}",
        killmail_time=at,
        solar_system_id=AMAMAKE,
        victim_character_id=pilot.character_id,
        victim_ship_type_id=ship,
        raw_killmail={
            "victim": {
                "character_id": pilot.character_id,
                "ship_type_id": ship,
                "items": [
                    {"item_type_id": type_id, "flag": flag}
                    for type_id, flag in items
                ],
            },
            "attackers": [],
        },
    )


def _claim(
    fleet_id: int, killmail_id: int, pilot: EveCharacter, **fields
) -> EveFleetShipReimbursement:
    killmail = FeedKillmail.objects.get(killmail_id=killmail_id)
    ship = killmail.victim_ship_type_id
    return EveFleetShipReimbursement.objects.create(
        fleet_id=fleet_id,
        user=pilot.user,
        external_killmail_link=(
            f"https://esi.evetech.net/killmails/{killmail_id}/{killmail.hash}"
        ),
        killmail_id=killmail_id,
        killmail_time=killmail.killmail_time,
        solar_system_name="Amamake",
        character_id=pilot.character_id,
        character_name=pilot.character_name,
        primary_character_id=pilot.character_id,
        primary_character_name=pilot.character_name,
        ship_type_id=ship,
        ship_name=TYPES[ship][0],
        **{"amount": TYPES[ship][3], "status": "pending", **fields},
    )


def _seed_history():
    """Decided claims for the SRP page: enough pilots for an average, some
    of them only in the all-time figures."""
    now = timezone.now()
    for number, (ship, status, days_ago) in enumerate(
        (
            (GUARDIAN, "approved", 20),
            (GUARDIAN, "approved", 30),
            (TEMPEST_FI, "approved", 40),
            (DAMNATION, "approved", 50),
            (DEVOTER, "rejected", 60),
            (EOS, "approved", 200),
        )
    ):
        name, _, _, amount = TYPES[ship]
        claim = EveFleetShipReimbursement.objects.create(
            external_killmail_link=f"https://zkillboard.com/kill/{number}/",
            killmail_id=number,
            character_id=9000 + number,
            character_name=f"Old Pilot {number}",
            primary_character_id=9000 + number,
            primary_character_name=f"Old Pilot {number}",
            ship_type_id=ship,
            ship_name=name,
            amount=amount,
            status=status,
        )
        EveFleetShipReimbursement.objects.filter(pk=claim.pk).update(
            created_at=now - timedelta(days=days_ago)
        )
    for ship, (_, _, _, amount) in TYPES.items():
        if amount:
            ShipReimbursementProgram.objects.filter(eve_type_id=ship).update(
                typical_value=int(amount / 0.8), typical_value_at=now
            )


def seed_srp_losses(admin: User, member: User, others: list[User]):
    ensure_onboarding_programs()
    program = OnboardingProgram.objects.get(pk=OnboardingProgramType.SRP)
    for user in (admin, member):
        UserOnboardingAcknowledgment.objects.create(
            user=user, program=program, acknowledged_version=program.version
        )
    # In production the Alliance group holds it.
    add_user_permission(member, "add_evefleetshipreimbursement")
    _seed_types()

    pilot = EveCharacter.objects.get(user=member)
    first, second = (
        EveCharacter.objects.filter(user=other).first() for other in others
    )

    start = _fleet(
        ONE_LOSS, "Defend the Amamake ihub", 1, [pilot, first, second]
    )
    EveFleetFitting.objects.create(
        eve_fleet_id=ONE_LOSS,
        name="Guardian",
        ship_id=GUARDIAN,
        eft_format=FIT,
        role="support",
    )
    died = start + timedelta(minutes=48)
    _loss(378801, pilot, GUARDIAN, died, FLOWN)
    _loss(378802, first, GUARDIAN, died, FLOWN)
    _loss(378803, second, TEMPEST_FI, died)
    _claim(
        ONE_LOSS,
        378802,
        first,
        comments="Primary for their first volley. Fell before reps landed.",
        fit_check={
            "status": "different",
            "fit_name": "Guardian",
            "missing": [
                {
                    "type_id": MEMBRANE,
                    "name": TYPES[MEMBRANE][0],
                    "quantity": 1,
                }
            ],
            "extra": [
                {
                    "type_id": DAMAGE_CONTROL,
                    "name": TYPES[DAMAGE_CONTROL][0],
                    "quantity": 1,
                }
            ],
        },
    )
    _claim(ONE_LOSS, 378803, second, comments="Held the gate too long.")

    start = _fleet(THREE_LOSSES, "Sosala timer", 2, [pilot])
    for number, ship in enumerate((GUARDIAN, TEMPEST_FI, HUGINN)):
        _loss(
            378901 + number,
            pilot,
            ship,
            start + timedelta(minutes=48 + 28 * number),
        )

    start = _fleet(EVERY_ANSWER, "Auga gate camp", 3, [pilot])
    for number, ship in enumerate(
        (DAMNATION, GUARDIAN, TEMPEST_FI, DEVOTER, SLASHER)
    ):
        _loss(
            379001 + number,
            pilot,
            ship,
            start + timedelta(minutes=20 * number),
        )
    now = timezone.now()
    _claim(EVERY_ANSWER, 379002, pilot)
    _claim(EVERY_ANSWER, 379003, pilot, status="approved", approved_at=now)
    _claim(
        EVERY_ANSWER,
        379004,
        pilot,
        status="rejected",
        denied_at=now,
        denial_reason="Wrong refit for this fleet.",
    )
    _seed_history()
