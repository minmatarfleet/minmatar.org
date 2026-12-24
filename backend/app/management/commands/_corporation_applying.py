"""A pilot looking for a corporation, for the application's specs (#3815).

The joiner has a main in no corporation of ours. Cinder Vanguard, on trial so
it stays last in the logo row, asks for more skill points than they have;
MegaCorp asks for nothing. MegaCorp lists EU hours and Cinder Vanguard US
and EU ones, for the corporation quiz (#3838). Everything here is
invented.
"""

from django.contrib.auth.models import User

from applications.models import CorporationRequirement
from discord.models import DiscordUser
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterSkill,
    EveCorporation,
)

JOINER_ID = 3815
JOINER_CHARACTER_ID = 90003815
ASKING_CORPORATION_ID = 98003815
MEGACORP_ID = 23456  # tech.testdata's MegaCorp


def seed_corporation_applying(alliance: EveAlliance) -> User:
    corporation = EveCorporation.objects.create(
        corporation_id=ASKING_CORPORATION_ID,
        name="Cinder Vanguard",
        alliance=alliance,
        trial=True,
        member_count=12,
        timezones="USTZ, EUTZ",
        introduction="Small gangs in lowsec, most evenings.",
        requirements="- Sense of humor",
    )
    CorporationRequirement.objects.create(
        corporation=corporation,
        kind=CorporationRequirement.KIND_SKILL_POINTS,
        params={"minimum": 20_000_000},
        who=CorporationRequirement.WHO_MAIN,
        importance=CorporationRequirement.IMPORTANCE_REQUIRED,
    )
    EveCorporation.objects.filter(corporation_id=MEGACORP_ID).update(
        timezones="EUTZ"
    )
    joiner = User.objects.create(id=JOINER_ID, username="Joiner")
    DiscordUser.objects.create(
        id=900000000000000000 + joiner.id,
        user=joiner,
        discord_tag=f"{joiner.username}#0",
    )
    character = EveCharacter.objects.create(
        character_id=JOINER_CHARACTER_ID,
        character_name="Ash Corvalis",
        user=joiner,
        esi_token_level="Basic",
    )
    EveCharacterSkill.objects.create(
        character=character,
        skill_id=3300,
        skill_name="Gunnery",
        skill_points=5_000_000,
        skill_level=5,
    )
    set_primary_character(joiner, character)
    return joiner
