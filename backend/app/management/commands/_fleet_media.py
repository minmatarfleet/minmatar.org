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


def _log(name: str, *, repairs: bool) -> str:
    """A fight of 14 minutes in three bursts, as the game writes it. With
    ``repairs`` it is a logistics pilot's."""
    lines = ["------", "  Gamelog", f"  Listener: {name}", "------"]
    targets = (("Rhea Castell", "Maller"), ("Oren Ferrow", "Harbinger"))
    friends = (("Ida Renko", "Rupture"), ("Bren Hakkar", "Hurricane"))
    for start in (0, 300, 700):
        for step in range(0, 140, 10):
            second = start + step
            at = f"[ 2026.12.01 19:{24 + second // 60}:{second % 60:02} ]"
            turn = step // 10
            pilot, ship = (friends if repairs else targets)[turn % 2]
            amount = 250 + 37 * (turn % 9)
            if repairs:
                done = (
                    f"{amount} remote armor repaired to {ship} [E2E] "
                    f"[{pilot}] - - Medium Remote Armor Repairer II"
                )
            else:
                done = (
                    f"{amount} to {pilot}[E2E]({ship}) - "
                    "425mm AutoCannon II - Hits"
                )
            lines.append(f"{at} (combat) {done}")
            if turn % 3 == 0:
                lines.append(
                    f"{at} (combat) {180 + turn * 12} from Yven Thane[E2E]"
                    "(Coercer) - Heavy Pulse Laser II - Hits"
                )
    return "\n".join(lines)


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
            log_text=_log(pilot.character_name, repairs=user == users[1]),
        )
