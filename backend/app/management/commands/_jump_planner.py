"""A pilot with capitals, who holds the warzone, and what died on the way,
for the jump planner's specs (#3877). The killers are real alliances, for
their logos; their numbers are invented.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from eveuniverse.models import EveGroup, EveType

from eveonline.constants import AMARR_FACTION_ID, MINMATAR_FACTION_ID
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacterAsset, EveCharacterSkill
from feed.models import FeedKillmail, FeedSystemContestedSnapshot
from tribes.models import Tribe, TribeGroup, TribeGroupMembership
from universe.jump.cynos import CYNOSURAL_FIELD_THEORY
from universe.models import CynoPilot

AMAMAKE, HUOLA, KOURMONEN, LAMAA, AUGA = (
    30002537,
    30003067,
    30003068,
    30003063,
    30002542,
)
SHIPS = (
    (19722, "Naglfar", 1_038_770_000_001, "Amamake - Our Fortizar"),
    (73787, "Naglfar Fleet Issue", 60015059, "Huola 6 - Logistic Support"),
    (28844, "Rhea", 1_038_770_000_001, "Amamake - Our Fortizar"),
    (22852, "Hel", 1_038_770_000_002, "Amamake - Our Keepstar"),
)
SKILLS = (21611, 21610, 29029)
FRATERNITY = {"corporation_id": 98599770, "alliance_id": 99003581}
INITIATIVE = {"corporation_id": 98599771, "alliance_id": 1900696668}
RAPIER = 11969


def _kill(number, type_id, system_id, hour, killers):
    FeedKillmail.objects.create(
        killmail_id=387700000 + number,
        hash=f"jump{number}",
        killmail_time=(timezone.now() - timedelta(days=3)).replace(hour=hour),
        solar_system_id=system_id,
        victim_ship_type_id=type_id,
        attacker_summary=[{"character_id": 1, **killers}],
        raw_killmail={},
    )


def _seed_cyno_pilot(user: User, *systems: str) -> None:
    """Willing, trained, and with a Rapier in each of these systems."""
    character = user_primary_character(user)
    CynoPilot.objects.create(character=character, user=user)
    EveCharacterSkill.objects.create(
        character=character,
        skill_id=CYNOSURAL_FIELD_THEORY,
        skill_name="Cynosural Field Theory",
        skill_points=0,
        skill_level=1,
    )
    for number, system in enumerate(systems):
        EveCharacterAsset.objects.create(
            character=character,
            type_id=RAPIER,
            type_name="Rapier",
            item_id=3877100 + 10 * user.id + number,
            location_id=1_038_770_000_100 + number,
            location_name=f"{system} - Our Raitaru",
        )


def _join_dreads(user: User) -> None:
    """Who flies a dread may ask for cynos."""
    tribe, _ = Tribe.objects.get_or_create(
        slug="capitals", defaults={"name": "Capitals"}
    )
    group, _ = TribeGroup.objects.get_or_create(
        code="capitals.dreads", defaults={"tribe": tribe, "name": "Dreads"}
    )
    TribeGroupMembership.objects.create(
        user=user,
        tribe_group=group,
        status=TribeGroupMembership.STATUS_ACTIVE,
    )


def seed_jump_planner(member: User, cyno_pilots: list[User]) -> None:
    first, second = cyno_pilots
    _seed_cyno_pilot(first, "Vimeini", "Tama")
    _seed_cyno_pilot(second, "Vimeini")
    _join_dreads(member)
    character = user_primary_character(member)
    for item_id, (type_id, name, location_id, place) in enumerate(SHIPS, 1):
        EveCharacterAsset.objects.create(
            character=character,
            type_id=type_id,
            type_name=name,
            item_id=3877000 + item_id,
            location_id=location_id,
            location_name=place,
        )
    for skill_id in SKILLS:
        EveCharacterSkill.objects.create(
            character=character,
            skill_id=skill_id,
            skill_name="",
            skill_points=0,
            skill_level=5,
        )
    for system_id, faction_id in (
        (HUOLA, AMARR_FACTION_ID),
        (KOURMONEN, AMARR_FACTION_ID),
        (LAMAA, AMARR_FACTION_ID),
        (AMAMAKE, MINMATAR_FACTION_ID),
        (AUGA, MINMATAR_FACTION_ID),
    ):
        FeedSystemContestedSnapshot.objects.create(
            solar_system_id=system_id,
            contested_percent=12,
            occupier_faction_id=faction_id,
            victor_faction_id=faction_id,
            captured_at=timezone.now(),
        )
    for type_id, name, group_id, group in (
        (19722, "Naglfar", 485, "Dreadnought"),
        (RAPIER, "Rapier", 833, "Force Recon Ship"),
    ):
        eve_group, _ = EveGroup.objects.get_or_create(
            id=group_id,
            defaults={
                "name": group,
                "published": True,
                "eve_category_id": 6,
            },
        )
        EveType.objects.get_or_create(
            id=type_id,
            defaults={"name": name, "published": True, "eve_group": eve_group},
        )
    for number, (type_id, hour, killers) in enumerate(
        (
            (19722, 21, FRATERNITY),
            (19722, 20, FRATERNITY),
            (RAPIER, 17, INITIATIVE),
            (RAPIER, 21, FRATERNITY),
            (RAPIER, 2, FRATERNITY),
        )
    ):
        _kill(number, type_id, AUGA, hour, killers)
        _kill(number + 100, type_id, 30002813, hour, killers)
