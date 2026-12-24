"""Pilots, fleets and killmails to count."""

from __future__ import annotations

from datetime import datetime
from itertools import count

import factory
from django.contrib.auth.models import Permission, User
from django.db.models import signals

from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.models import (
    EveCharacter,
    EveCharacterKillmail,
    EveCharacterKillmailAttacker,
    EvePlayer,
)
from eveuniverse.models import EveCategory, EveGroup, EveType
from fleets.models import EveFleet, EveFleetInstance, EveFleetInstanceMember

AUGA = 30002542
AMAMAKE = 30002537
HOSTILE_ALLIANCE = 99000001

MUNINN = 12015
SCYTHE = 631
SCIMITAR = 11987
NAGLFAR = 19722
CAPSULE = 670
HAULER = 650

_ids = count(500_000)


def seed_ships() -> None:
    category, _ = EveCategory.objects.get_or_create(
        id=6, defaults={"name": "Ship", "published": True}
    )
    for type_id, name, group_id, group_name in (
        (MUNINN, "Muninn", 358, "Heavy Assault Cruiser"),
        (SCIMITAR, "Scimitar", 832, "Logistics"),
        (NAGLFAR, "Naglfar", 485, "Dreadnought"),
        (CAPSULE, "Capsule", 29, "Capsule"),
        (HAULER, "Mammoth", 28, "Hauler"),
    ):
        group, _ = EveGroup.objects.get_or_create(
            id=group_id,
            defaults={
                "name": group_name,
                "published": True,
                "eve_category": category,
            },
        )
        EveType.objects.get_or_create(
            id=type_id,
            defaults={"name": name, "published": True, "eve_group": group},
        )


def make_pilot(name: str, *alts: str) -> tuple[User, list[EveCharacter]]:
    """A user with a main called ``name``, and any alts."""
    user = User.objects.create(username=f"handle-{name.lower()}")
    characters = [
        EveCharacter.objects.create(
            character_id=next(_ids), character_name=character_name, user=user
        )
        for character_name in (name, *alts)
    ]
    EvePlayer.objects.create(
        user=user, nickname=name, primary_character=characters[0]
    )
    return user, characters


def allow_viewing(user: User) -> User:
    """The legacy permission behind tribes.roster.view."""
    user.user_permissions.add(
        Permission.objects.get(
            codename="add_evecharactertag",
            content_type__app_label="eveonline",
        )
    )
    return User.objects.get(id=user.id)


def make_kill(
    at: datetime,
    *pilots,
    system: int = AUGA,
    others: int = 0,
    ship: int = MUNINN,
    victim: EveCharacter | None = None,
    victim_ship: int = MUNINN,
    alliance: int = MINMATAR_FLEET_ALLIANCE_ID,
) -> EveCharacterKillmail:
    """A mail with our ``pilots`` and ``others`` strangers on it. The victim
    is a stranger unless one of ours is given."""
    killmail_id = next(_ids)
    mail = EveCharacterKillmail.objects.create(
        id=killmail_id,
        killmail_id=killmail_id,
        killmail_hash="x",
        killmail_time=at,
        solar_system_id=system,
        ship_type_id=victim_ship,
        victim_character_id=victim.character_id if victim else 1,
        victim_alliance_id=(
            MINMATAR_FLEET_ALLIANCE_ID if victim else HOSTILE_ALLIANCE
        ),
        attackers="[]",
        items="[]",
        character=victim or pilots[0],
    )
    for pilot in pilots:
        EveCharacterKillmailAttacker.objects.create(
            killmail=mail,
            character_id=pilot.character_id,
            alliance_id=alliance,
            ship_type_id=ship,
        )
    for _ in range(others):
        EveCharacterKillmailAttacker.objects.create(
            killmail=mail,
            character_id=next(_ids),
            alliance_id=HOSTILE_ALLIANCE,
            ship_type_id=ship,
        )
    return mail


@factory.django.mute_signals(signals.pre_save, signals.post_save)
def make_fleet(
    at: datetime,
    fc: User,
    *crew: tuple[EveCharacter, int],
    system: int = AUGA,
    **fields,
) -> EveFleet:
    """A fleet ``fc`` led, with ``(character, ship)`` crew last seen in
    ``system``."""
    fleet = EveFleet.objects.create(
        **{
            "description": "Roam",
            "type": "strategic",
            "start_time": at,
            "created_by": fc,
            "status": "complete",
            **fields,
        }
    )
    instance = EveFleetInstance.objects.create(id=next(_ids), eve_fleet=fleet)
    for character, ship in crew:
        EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character.character_id,
            character_name=character.character_name,
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=ship,
            ship_name="",
            solar_system_id=system,
            solar_system_name="",
            squad_id=1,
            wing_id=1,
        )
    return fleet
