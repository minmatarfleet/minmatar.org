"""The chief's membership review on the e2e stack (seed_e2e).

Capitals / Dreads (TRIBE_GROUP_ID 950) needs a Naglfar on staging and
Capital Ships IV plus Minmatar Dreadnought III, and full members only. The
admin persona is its chief. Every pilot here is invented: their character
ids are below 10000, so EVE's image server shows its default portrait.

- Requests: Vessa Korder (qualified; her hauler's Naglfar is on staging, a
  decline 100 days ago), Teo Harrowind (unqualified; his only Naglfar is in
  Jita and he is still on trial) and Ilka Danesh (qualified, applied today).
- Members: Rurik Valtane (active, in the group's fleets), Anja Strell (no
  longer qualifies: she sold her Naglfar).
- Inactive: Doran Kett, removed 20 days ago.

docs/tribes/membership-review.md describes the page.
"""

from datetime import timedelta
from itertools import count

from django.contrib.auth.models import User
from django.utils import timezone

from alliance.models import AllianceHealthSnapshot
from discord.models import DiscordUser
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterCorporationHistory,
    EveCharacterKillmail,
    EveCharacterKillmailAttacker,
    EveCorporation,
    EveLocation,
)
from eveonline.models.characters import EveCharacterSkill
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from fleets.models import EveFleet, EveFleetInstance, EveFleetInstanceMember
from groups.models import UserCommunityStatus, UserCommunityStatusHistory
from groups.tasks import update_affiliation
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupChief,
    TribeGroupMembership,
    TribeGroupMembershipCharacter,
    TribeGroupMembershipHistory,
    TribeGroupRequirement,
    TribeGroupRequirementAssetType,
    TribeGroupRequirementSkill,
)

TRIBE_GROUP_ID = 950
CORP_ID = 23456  # tech.testdata's MegaCorp
NAGLFAR = 19722
CAPITAL_SHIPS = 20533
MINMATAR_DREADNOUGHT = 20532
STAGING_ID = 60009001
JITA_ID = 60003760
RIFTER = 587

WELCOME = (
    "Glad to have you. Form-ups go out in #dreads an hour before: "
    "bring your Naglfar to staging and fit it from the doctrine."
)

_ids = count(9101)


def _eve_type(type_id: int, name: str, group_id: int, group_name: str):
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveCategory, EveGroup, EveType

    category, _ = EveCategory.objects.get_or_create(
        id=6 if group_id != 257 else 16,
        defaults={"name": "Ship", "published": True},
    )
    group, _ = EveGroup.objects.get_or_create(
        id=group_id,
        defaults={
            "name": group_name,
            "published": True,
            "eve_category": category,
        },
    )
    eve_type, _ = EveType.objects.get_or_create(
        id=type_id,
        defaults={"name": name, "eve_group": group, "published": True},
    )
    return eve_type


def _pilot(user_id: int, names: list[str], corp: EveCorporation):
    user = User.objects.create(id=user_id, username=names[0].replace(" ", ""))
    characters = [
        EveCharacter.objects.create(
            character_id=next(_ids),
            character_name=name,
            corporation_id=corp.corporation_id,
            alliance_id=corp.alliance.alliance_id if corp.alliance else None,
            user=user,
            esi_token_level="Basic",
        )
        for name in names
    ]
    set_primary_character(user, characters[0])
    # Pages read the pilot's Discord account; the DMs go nowhere in e2e.
    DiscordUser.objects.create(
        id=900000000000000000 + user_id,
        user=user,
        discord_tag=f"{user.username}#0",
    )
    # Alliance affiliation, so the pilot may apply (the tribes.apply
    # feature). Before any membership: the pass retires tribe memberships
    # it does not expect.
    update_affiliation(user.id)
    return user, characters


def _skills(character, capital: int, dread: int):
    for skill_id, name, level in (
        (CAPITAL_SHIPS, "Capital Ships", capital),
        (MINMATAR_DREADNOUGHT, "Minmatar Dreadnought", dread),
    ):
        if level:
            EveCharacterSkill.objects.create(
                character=character,
                skill_id=skill_id,
                skill_name=name,
                skill_level=level,
                skill_points=level * 250_000,
            )


def _naglfar(character, location_id: int, location_name: str):
    EveCharacterAsset.objects.create(
        character=character,
        type_id=NAGLFAR,
        type_name="Naglfar",
        location_id=location_id,
        location_name=location_name,
    )


def _status(user, chief, trial_days_ago: int, promoted_days_ago=None):
    """Trial from trial_days_ago, promoted by the chief promoted_days_ago
    (still on trial without it). The status row's signal logs a change at
    now, and changed_at is auto_now_add, so the history is rewritten after.
    """
    now = timezone.now()
    UserCommunityStatus.objects.create(
        user=user,
        status=(
            UserCommunityStatus.STATUS_TRIAL
            if promoted_days_ago is None
            else UserCommunityStatus.STATUS_ACTIVE
        ),
    )
    UserCommunityStatusHistory.objects.filter(user=user).delete()
    changes = [(None, UserCommunityStatus.STATUS_TRIAL, None, trial_days_ago)]
    if promoted_days_ago is not None:
        changes.append(
            (
                UserCommunityStatus.STATUS_TRIAL,
                UserCommunityStatus.STATUS_ACTIVE,
                chief,
                promoted_days_ago,
            )
        )
    for from_status, to_status, by, days_ago in changes:
        row = UserCommunityStatusHistory.objects.create(
            user=user,
            from_status=from_status,
            to_status=to_status,
            changed_by=by,
        )
        UserCommunityStatusHistory.objects.filter(pk=row.pk).update(
            changed_at=now - timedelta(days=days_ago)
        )


class _Fleets:
    """Fleets with one instance each; trial fleets fly the doctrine's
    Rifter, group fleets a Naglfar under the Dreads group."""

    def __init__(self, fc, doctrine, group):
        self.fc = fc
        self.doctrine = doctrine
        self.group = group
        self.instance_ids = count(990001)

    def fly(self, character, days_ago: float, in_group: bool = False):
        start = timezone.now() - timedelta(days=days_ago)
        fleet = EveFleet.objects.create(
            type="strategic" if in_group else "non_strategic",
            start_time=start,
            created_by=self.fc,
            doctrine=None if in_group else self.doctrine,
            host_group=self.group if in_group else None,
            status="complete",
        )
        instance = EveFleetInstance.objects.create(
            id=next(self.instance_ids),
            eve_fleet=fleet,
            start_time=start,
            end_time=start + timedelta(hours=2),
        )
        EveFleetInstanceMember.objects.create(
            eve_fleet_instance=instance,
            character_id=character.character_id,
            character_name=character.character_name,
            join_time=start + timedelta(minutes=5),
            role="squad_member",
            role_name="Squad Member",
            ship_type_id=NAGLFAR if in_group else RIFTER,
            ship_name="Naglfar" if in_group else "Rifter",
            solar_system_id=30002537,
            solar_system_name="Amamake",
            squad_id=1,
            wing_id=1,
        )


def _kills(character, days_ago: list[float], ship_type_id: int):
    for index, ago in enumerate(days_ago):
        killmail = EveCharacterKillmail.objects.create(
            id=8_000_000 + character.character_id * 100 + index,
            killmail_id=8_000_000 + character.character_id * 100 + index,
            killmail_hash="e2e",
            killmail_time=timezone.now() - timedelta(days=ago),
            solar_system_id=30002537,
            ship_type_id=587,
            victim_character_id=1,
            attackers=[],
            items=[],
            character=character,
        )
        EveCharacterKillmailAttacker.objects.create(
            killmail=killmail,
            character_id=character.character_id,
            corporation_id=character.corporation_id,
            ship_type_id=ship_type_id,
        )


def _history(membership, to_status, days_ago, by=None, **fields):
    from_status = fields.pop("from_status", "")
    TribeGroupMembershipHistory.objects.create(
        membership=membership,
        from_status=from_status,
        to_status=to_status,
        changed_at=timezone.now() - timedelta(days=days_ago),
        changed_by=by,
        **fields,
    )


def _apply(user, group, characters, days_ago: float, status="pending"):
    membership = TribeGroupMembership.objects.create(
        user=user, tribe_group=group, status=status
    )
    # The status signal logs "applied now"; the seed writes its own dates.
    TribeGroupMembershipHistory.objects.filter(membership=membership).delete()
    TribeGroupMembership.objects.filter(pk=membership.pk).update(
        created_at=timezone.now() - timedelta(days=days_ago)
    )
    for character in characters:
        TribeGroupMembershipCharacter.objects.create(
            membership=membership, character=character
        )
    return membership


def _snapshot(pilots: dict[int, tuple[int, int, float]]):
    """The health snapshot's 90-day peers and trial lengths: the pilots
    under review plus six invented full members of MegaCorp."""
    rows = {
        **{str(uid): list(values) for uid, values in pilots.items()},
        **{
            str(9900 + i): [f, k, v]
            for i, (f, k, v) in enumerate(
                [(4, 2, 6.0), (9, 5, 14.0), (12, 9, 20.0), (6, 3, 9.0)]
                + [(15, 14, 30.0), (2, 0, 3.0)]
            )
        },
    }
    peers = {
        "baseline": {},
        "users": {},
        "corp_90d": {
            "users": rows,
            "corp": {uid: CORP_ID for uid in rows},
            "active": {uid: True for uid in rows},
        },
    }
    AllianceHealthSnapshot.objects.create(
        payload={
            "hygiene": {
                "peers": peers,
                "trial_lengths": {
                    "by_corp": {str(CORP_ID): {"days": 52, "count": 8}},
                    "alliance": {"days": 47, "count": 40},
                },
            }
        }
    )


def seed_membership_review(chief: User):  # pylint: disable=too-many-locals
    corp = EveCorporation.objects.get(corporation_id=CORP_ID)
    tribe = Tribe.objects.get(slug="capitals")
    group = TribeGroup.objects.create(
        id=TRIBE_GROUP_ID,
        tribe=tribe,
        name="Dreads",
        code="capitals.dreads",
        welcome_note=WELCOME,
        require_off_trial=True,
    )
    TribeGroupChief.objects.create(tribe_group=group, region="US", user=chief)

    staging = EveLocation.objects.create(
        location_id=STAGING_ID,
        location_name="Amamake - Freeport",
        solar_system_id=30002537,
        solar_system_name="Amamake",
        short_name="Amamake",
        # tech.testdata already has the active staging; a required
        # location is all the requirement needs.
        staging_active=False,
    )
    requirement = TribeGroupRequirement.objects.create(tribe_group=group)
    hull = TribeGroupRequirementAssetType.objects.create(
        requirement=requirement,
        eve_type=_eve_type(NAGLFAR, "Naglfar", 485, "Dreadnought"),
    )
    hull.locations.add(staging)
    for skill_id, name, level in (
        (CAPITAL_SHIPS, "Capital Ships", 4),
        (MINMATAR_DREADNOUGHT, "Minmatar Dreadnought", 3),
    ):
        TribeGroupRequirementSkill.objects.create(
            requirement=requirement,
            eve_type=_eve_type(skill_id, name, 257, "Spaceship Command"),
            minimum_level=level,
        )

    fitting = EveFitting.objects.get(name="AC Rifter")
    doctrine = EveDoctrine.objects.create(
        name="AC Rifters", type="non_strategic", description="E2E"
    )
    EveDoctrineFitting.objects.create(
        doctrine=doctrine, fitting=fitting, role="primary"
    )
    fleets = _Fleets(chief, doctrine, group)

    # Requests ---------------------------------------------------------
    vessa, (vessa_main, vessa_hauler, _) = _pilot(
        9001, ["Vessa Korder", "Vessa Hauler", "Vessa Scout"], corp
    )
    _naglfar(vessa_hauler, STAGING_ID, "Amamake - Freeport")
    _naglfar(
        vessa_main, JITA_ID, "Jita IV - Moon 4 - Caldari Navy Assembly Plant"
    )
    _skills(vessa_main, 4, 2)
    _skills(vessa_hauler, 5, 4)
    _status(vessa, chief, trial_days_ago=170, promoted_days_ago=121)
    EveCharacterCorporationHistory.objects.create(
        character=vessa_main,
        record_id=1,
        corporation_id=CORP_ID,
        start_date=timezone.now() - timedelta(days=174),
    )
    for week, per_week in enumerate([2, 3, 4, 3, 5, 4, 3]):
        for n in range(per_week):
            fleets.fly(vessa_main, 168 - week * 7 - n)
    _kills(vessa_main, [160, 150, 149, 140, 133, 130, 125], RIFTER)
    membership = _apply(vessa, group, [vessa_main, vessa_hauler], 110)
    _history(membership, "pending", 110, vessa)
    _history(
        membership,
        "inactive",
        100,
        chief,
        from_status="pending",
        reason="denied",
        decision_reason="missing_asset",
        message="Your Naglfar is in Jita. Move it to staging and apply again.",
        reapply_after=timezone.now() - timedelta(days=70),
    )
    _history(membership, "pending", 4, vessa, from_status="inactive")

    teo, (teo_main, teo_alt) = _pilot(
        9002, ["Teo Harrowind", "Teo Harrowind II"], corp
    )
    _naglfar(
        teo_main, JITA_ID, "Jita IV - Moon 4 - Caldari Navy Assembly Plant"
    )
    _skills(teo_main, 4, 3)
    _skills(teo_alt, 3, 0)
    _status(teo, chief, trial_days_ago=24)
    EveCharacterCorporationHistory.objects.create(
        character=teo_main,
        record_id=2,
        corporation_id=CORP_ID,
        start_date=timezone.now() - timedelta(days=26),
    )
    for ago in (22, 20, 15, 9, 3):
        fleets.fly(teo_main, ago)
    membership = _apply(teo, group, [teo_main], 12)
    _history(membership, "pending", 12, teo)

    ilka, (ilka_main,) = _pilot(9003, ["Ilka Danesh"], corp)
    _naglfar(ilka_main, STAGING_ID, "Amamake - Freeport")
    _skills(ilka_main, 5, 3)
    _status(ilka, chief, trial_days_ago=300, promoted_days_ago=240)
    membership = _apply(ilka, group, [ilka_main], 0.2)
    _history(membership, "pending", 0.2, ilka)

    # Members ----------------------------------------------------------
    rurik, (rurik_main,) = _pilot(9004, ["Rurik Valtane"], corp)
    _naglfar(rurik_main, STAGING_ID, "Amamake - Freeport")
    _skills(rurik_main, 5, 5)
    _status(rurik, chief, trial_days_ago=400, promoted_days_ago=350)
    membership = _apply(rurik, group, [rurik_main], 130, status="active")
    TribeGroupMembership.objects.filter(pk=membership.pk).update(
        approved_at=timezone.now() - timedelta(days=128), approved_by=chief
    )
    _history(membership, "pending", 130, rurik)
    _history(membership, "active", 128, chief, from_status="pending")
    for ago in (80, 61, 45, 30, 16, 6):
        fleets.fly(rurik_main, ago, in_group=True)
    _kills(rurik_main, [61, 45, 45, 16, 6], NAGLFAR)

    anja, (anja_main,) = _pilot(9005, ["Anja Strell"], corp)
    _skills(anja_main, 4, 3)
    _status(anja, chief, trial_days_ago=500, promoted_days_ago=440)
    membership = _apply(anja, group, [anja_main], 200, status="active")
    TribeGroupMembership.objects.filter(pk=membership.pk).update(
        approved_at=timezone.now() - timedelta(days=198), approved_by=chief
    )
    _history(membership, "pending", 200, anja)
    _history(membership, "active", 198, chief, from_status="pending")
    fleets.fly(anja_main, 70, in_group=True)

    doran, (doran_main,) = _pilot(9006, ["Doran Kett"], corp)
    _skills(doran_main, 4, 3)
    _status(doran, chief, trial_days_ago=500, promoted_days_ago=450)
    membership = _apply(doran, group, [doran_main], 300, status="inactive")
    TribeGroupMembership.objects.filter(pk=membership.pk).update(
        approved_at=timezone.now() - timedelta(days=298),
        left_at=timezone.now() - timedelta(days=20),
        removed_by=chief,
    )
    _history(membership, "pending", 300, doran)
    _history(membership, "active", 298, chief, from_status="pending")
    _history(
        membership,
        "inactive",
        20,
        chief,
        from_status="active",
        reason="removed",
    )

    _snapshot(
        {
            vessa.pk: (14, 10, 22.0),
            teo.pk: (5, 1, 4.0),
            ilka.pk: (8, 4, 11.0),
            rurik.pk: (13, 12, 25.0),
            anja.pk: (1, 0, 2.0),
        }
    )
    return {"applicant": teo}
