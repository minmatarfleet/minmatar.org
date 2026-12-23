"""Finished fleets with fights, for the after action report specs (#3789).

The admin is the FC of both. Fleet 3791 has two fights and no report yet;
3792 has a report. Everything here is invented.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.models import EveCharacter
from feed.models import FeedKillmail
from fleets.helpers.fights import timeline
from fleets.models import EveFleet, EveFleetAar, EveFleetInstanceMember

from ._srp_losses import (
    AMAMAKE,
    DAMNATION,
    GUARDIAN,
    HUGINN,
    SLASHER,
    TEMPEST_FI,
    _fleet,
)

NO_REPORT, REPORT = 3791, 3792
THEIRS = 99000500


def _kill(killmail_id, at, *, victim, ship, attackers, isk, ours=False):
    FeedKillmail.objects.create(
        killmail_id=killmail_id,
        hash=f"{killmail_id:040x}",
        killmail_time=at,
        solar_system_id=AMAMAKE,
        victim_character_id=victim,
        victim_ship_type_id=ship,
        attacker_summary=[
            {
                "character_id": attacker,
                "alliance_id": THEIRS if ours else MINMATAR_FLEET_ALLIANCE_ID,
            }
            for attacker in attackers
        ],
        raw_killmail={
            "victim": {
                "character_id": victim,
                "ship_type_id": ship,
                "alliance_id": MINMATAR_FLEET_ALLIANCE_ID if ours else THEIRS,
            },
            "attackers": [],
        },
        zkb_meta={"totalValue": isk},
    )


def _fight(fleet_id: int, start, pilots: list[EveCharacter]):
    """Two fights 40 minutes apart: eight kills and three losses."""
    ids = [pilot.character_id for pilot in pilots]
    ships = (TEMPEST_FI, DAMNATION, HUGINN, SLASHER, GUARDIAN)
    for number, ship in enumerate(ships):
        _kill(
            fleet_id * 100 + number,
            start + timedelta(minutes=22 + number),
            victim=70000 + number,
            ship=ship,
            attackers=ids,
            isk=(5 - number) * 250_000_000,
        )
    for number in range(3):
        _kill(
            fleet_id * 100 + 10 + number,
            start + timedelta(minutes=62 + number),
            victim=70010 + number,
            ship=HUGINN,
            attackers=ids,
            isk=200_000_000,
        )
        _kill(
            fleet_id * 100 + 20 + number,
            start + timedelta(minutes=63 + number),
            victim=ids[number % len(ids)],
            ship=GUARDIAN,
            attackers=[70020, 70021],
            isk=300_000_000,
            ours=True,
        )
    timeline.rebuild(EveFleet.objects.get(id=fleet_id))


def seed_fleet_aars(users: list[User]):
    """After ``seed_srp_losses``, which makes the ship types and Amamake."""
    pilots = [EveCharacter.objects.filter(user=user).first() for user in users]
    for fleet_id, objective, days in (
        (NO_REPORT, "Defend the Amamake ihub", 4),
        (REPORT, "Bridge onto the Auga timer", 5),
    ):
        start = _fleet(fleet_id, objective, days, pilots)
        EveFleetInstanceMember.objects.filter(
            eve_fleet_instance_id=fleet_id,
            character_id=pilots[0].character_id,
        ).update(ship_type_id=TEMPEST_FI, ship_name="Tempest Fleet Issue")
        _fight(fleet_id, start, pilots)

    EveFleetAar.objects.create(
        eve_fleet_id=REPORT,
        title="Two rounds over the Auga timer",
        prologue=(
            "Scouts saw 60 forming an hour before the timer. "
            f"@{pilots[0].character_name} took the first volley and **held**."
        ),
        moments=[
            {
                "at": "",
                "time": "19:22",
                "label": "Amamake, 5 killed, 0 lost",
                "text": "They landed at zero and we were waiting.",
            },
            {
                "at": "",
                "time": "20:02",
                "label": "Amamake, 3 killed, 3 lost",
                "text": "Second round on the gate.",
            },
        ],
        went_well=["Logi held every broadcast in round one."],
        next_time=["Bring a third Huginn.", "Warp the scout in earlier."],
        closing="Thank you to everyone who stayed late.",
        posted_at=timezone.now(),
        updated_by=users[0],
    )
