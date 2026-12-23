"""Finished fleets to share from, for the share the fight specs (#3809).

Nobody has shared anything from fleet 3793; pilots shared seven videos and
three combat logs from 3794. Screenshots need the storage bucket, which the
browser tests don't have. Everything here is invented.
"""

from django.contrib.auth.models import User

from combatlog.models import CombatLog
from eveonline.models import EveCharacter
from fleets.models import EveFleet, EveFleetInstanceMember, EveFleetMedia

from ._srp_losses import TEMPEST_FI, _fleet

NOTHING_SHARED, SHARED = 3793, 3794


def seed_fleet_media(users: list[User]):
    """After ``seed_srp_losses``. The first user is the one who shared."""
    pilots = [EveCharacter.objects.filter(user=user).first() for user in users]
    for fleet_id, objective, days in (
        (NOTHING_SHARED, "Hold the Kourmonen gate", 2),
        (SHARED, "Clear the Huola plex", 3),
    ):
        _fleet(fleet_id, objective, days, pilots)
    EveFleetInstanceMember.objects.filter(
        eve_fleet_instance_id=SHARED, character_id=pilots[0].character_id
    ).update(ship_type_id=TEMPEST_FI, ship_name="Tempest Fleet Issue")

    fleet = EveFleet.objects.get(id=SHARED)
    for number in range(7):
        EveFleetMedia.objects.create(
            eve_fleet=fleet,
            user=users[0],
            kind=EveFleetMedia.Kind.VIDEO,
            video_id=f"e2e-video-{number}",
            title=f"Huola plex, part {number + 1}",
            attached=True,
        )
    for pilot, user in zip(pilots, users):
        CombatLog.objects.create(
            fleet=fleet,
            created_by=user,
            character_name=pilot.character_name,
            log_text="",
        )
