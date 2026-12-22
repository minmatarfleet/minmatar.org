"""Puts a test corporation in the alliance: its roles count only there."""

from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.models import EveAlliance


def member_alliance() -> EveAlliance:
    alliance, _ = EveAlliance.objects.get_or_create(
        alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
        defaults={"name": "Minmatar Fleet"},
    )
    return alliance
