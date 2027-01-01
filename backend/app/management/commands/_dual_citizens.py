"""Seed a pilot whose account page asks for their dual citizen character.

Rhea Solvan flies in the member corporation, with an alt in another group:
Ivo Marr, whom the page offers to link (docs/dual-citizens.md). Torvin Hale
has applied to it, and nobody has flagged them.
"""

from django.contrib.auth.models import User

from applications.models import EveCorporationApplication
from dual_citizens.models import DualCitizenFlag
from eveonline.models import EveCharacter, EveCorporation

from ._recruits import CHARACTER_BASE, _pilot

USER_ID = 423200
APPLICANT_ID = 423201
APPLICATION_ID = 423200
# Invented: another alliance, and its corporation.
OTHER_ALLIANCE_ID = 99423201
OTHER_CORPORATION_ID = 98423201


def seed_dual_citizens(corp: EveCorporation, leader: User) -> User:
    pilot = _pilot(USER_ID, "Rhea Solvan", [(90, corp)])
    EveCharacter.objects.create(
        character_id=CHARACTER_BASE + USER_ID + 50,
        character_name="Ivo Marr",
        user=pilot,
        corporation_id=OTHER_CORPORATION_ID,
        alliance_id=OTHER_ALLIANCE_ID,
        esi_token_level="Basic",
    )
    DualCitizenFlag.objects.create(
        user=pilot,
        source=DualCitizenFlag.Source.LEADER,
        reason="Told us in voice they also fly in another alliance",
        flagged_by=leader,
    )
    applicant = _pilot(APPLICANT_ID, "Torvin Hale", [(400, None)])
    # bulk_create: a created application otherwise opens a Discord thread.
    EveCorporationApplication.objects.bulk_create(
        [
            EveCorporationApplication(
                id=APPLICATION_ID,
                user=applicant,
                corporation_id=corp.corporation_id,
                description="I've flown on two of your public fleets.",
            )
        ]
    )
    return pilot
