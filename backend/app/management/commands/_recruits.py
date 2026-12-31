"""Pilots accepted into MegaCorp and Cinder Vanguard, for Corporation
applications > Recruits (#4111): one for each status. Everything here is
invented.

Halla Brenn accepts applications and leads no corporation. Sela Draith's main
is a director of Cinder Vanguard and an alt of theirs is one of MegaCorp.
Corin Vale accepts applications for Cinder Vanguard, and an alt of theirs is
the CEO of Two Rifters, an associate corporation.
"""

from datetime import timedelta
from typing import Optional

from django.contrib.auth.models import Group, User
from django.utils import timezone

from applications.models import EveCorporationApplication
from discord.models import DiscordUser
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCorporation,
)
from groups.helpers import ensure_recruiter_application_permissions
from groups.models import UserCommunityStatus, UserCommunityStatusHistory
from groups.tasks import update_affiliation
from tech import testdata

from ._associates import ASSOCIATES
from ._corporation_applying import ASKING_CORPORATION_ID

# Users, and their characters after CHARACTER_BASE, count up from here.
FIRST_ID = 411100
CHARACTER_BASE = 90000000
# NPC corporation: where pilots are before they join and after they leave.
STARTER_CORPORATION_ID = 1000171

TRIAL = UserCommunityStatus.STATUS_TRIAL
ACTIVE = UserCommunityStatus.STATUS_ACTIVE
ON_LEAVE = UserCommunityStatus.STATUS_ON_LEAVE


def _ago(days: int):
    return timezone.now() - timedelta(days=days)


def _character(
    user: User,
    character_id: int,
    name: str,
    stints: list[tuple[int, Optional[EveCorporation]]],
) -> EveCharacter:
    """A character that joined each corporation that many days ago; None is
    a corporation that isn't ours."""
    character = EveCharacter.objects.create(
        character_id=character_id, character_name=name
    )
    corporation = stints[-1][1]
    if corporation is None:
        character.corporation_id = STARTER_CORPORATION_ID
        character.user = user
        character.esi_token_level = "Basic"
    else:
        testdata.setup_char(character, corporation, user)
    character.save()
    for number, (days, joined) in enumerate(stints):
        EveCharacterCorporationHistory.objects.create(
            character=character,
            record_id=number,
            corporation_id=(
                joined.corporation_id if joined else STARTER_CORPORATION_ID
            ),
            start_date=_ago(days),
        )
    return character


def _pilot(user_id: int, name: str, stints) -> User:
    user = User.objects.create(id=user_id, username=name.replace(" ", ""))
    DiscordUser.objects.create(
        id=900000000000000000 + user.id,
        user=user,
        discord_tag=f"{user.username}#0",
    )
    set_primary_character(
        user, _character(user, CHARACTER_BASE + user_id, name, stints)
    )
    update_affiliation(user.id)
    return user


def _accepted(
    user: User, corporation: EveCorporation, by: Optional[User], days: int
) -> None:
    """Accepted that many days ago, a day after applying. bulk_create: a
    saved application opens a Discord thread."""
    [application] = EveCorporationApplication.objects.bulk_create(
        [
            EveCorporationApplication(
                user=user,
                corporation_id=corporation.corporation_id,
                status="accepted",
                processed_by=by,
            )
        ]
    )
    EveCorporationApplication.objects.filter(pk=application.pk).update(
        created_at=_ago(days + 1), updated_at=_ago(days)
    )


def _set_status(user: User, *statuses: str, days: int = 0) -> None:
    """The statuses they went through, the last one that many days ago."""
    for status in statuses:
        UserCommunityStatus.objects.update_or_create(
            user=user, defaults={"status": status}
        )
    newest = UserCommunityStatusHistory.objects.filter(user=user).latest("pk")
    UserCommunityStatusHistory.objects.filter(pk=newest.pk).update(
        changed_at=_ago(days)
    )


def seed_recruits(
    megacorp: EveCorporation, leader: User
) -> tuple[User, User, User]:
    """Returns the recruiter, the director of two corporations and the
    recruiter who leads an alt corporation."""
    vanguard = EveCorporation.objects.get(corporation_id=ASKING_CORPORATION_ID)

    recruiter = _pilot(FIRST_ID, "Halla Brenn", [(400, megacorp)])
    recruiters = Group.objects.create(name="Corp Mega Recruiter")
    ensure_recruiter_application_permissions(recruiters)
    recruiter.groups.add(recruiters)

    two_corps = _pilot(FIRST_ID + 1, "Sela Draith", [(400, vanguard)])
    vanguard.directors.add(two_corps.eveplayer.primary_character)
    megacorp.directors.add(
        _character(
            two_corps,
            CHARACTER_BASE + FIRST_ID + 50,
            "Sela Draith II",
            [(300, megacorp)],
        )
    )

    alt_corp = EveCorporation.objects.get(corporation_id=max(ASSOCIATES))
    alt_ceo = _pilot(FIRST_ID + 2, "Corin Vale", [(400, vanguard)])
    alt_ceo.groups.add(recruiters)
    alt_corp.ceo = _character(
        alt_ceo,
        CHARACTER_BASE + FIRST_ID + 52,
        "Corin Vale II",
        [(300, alt_corp)],
    )
    alt_corp.save()

    start = (900, None)
    # Name, corporation, who accepted, days since, where they went,
    # statuses, days since the last one.
    for number, (name, into, by, days, went, statuses, since) in enumerate(
        (
            ("Ilsa Sorn", megacorp, leader, 1, [], (), 0),
            (
                "Kaelen Vorn",
                megacorp,
                recruiter,
                10,
                [(9, megacorp)],
                (TRIAL,),
                9,
            ),
            ("Orrin Dahl", megacorp, None, 18, [(17, megacorp)], (TRIAL,), 17),
            (
                "Mira Aldis",
                megacorp,
                leader,
                40,
                [(39, megacorp)],
                (TRIAL, ON_LEAVE),
                5,
            ),
            (
                "Jorin Dask",
                megacorp,
                leader,
                80,
                [(79, megacorp)],
                (TRIAL, ACTIVE),
                6,
            ),
            (
                "Pell Eskar",
                megacorp,
                recruiter,
                100,
                [(99, megacorp), (20, vanguard)],
                (TRIAL, ACTIVE),
                30,
            ),
            (
                "Rusk Ulma",
                megacorp,
                recruiter,
                120,
                [(119, megacorp), (60, None)],
                (),
                0,
            ),
            ("Toma Rask", vanguard, None, 22, [(21, vanguard)], (TRIAL,), 21),
            ("Nessa Quill", vanguard, alt_ceo, 3, [], (), 0),
            ("Bram Oster", alt_corp, None, 12, [(11, alt_corp)], (), 0),
        )
    ):
        pilot = _pilot(FIRST_ID + 10 + number, name, [start, *went])
        _accepted(pilot, into, by, days)
        if statuses:
            _set_status(pilot, *statuses, days=since)
    return recruiter, two_corps, alt_ceo
