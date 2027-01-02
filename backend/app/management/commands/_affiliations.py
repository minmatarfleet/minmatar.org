"""Groups we have a standing with, and what is saved about them, for the
Affiliations specs (#3875). Every group and pilot here is invented.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from intel.models import (
    IntelAffiliation,
    IntelBloc,
    IntelCoalitionMember,
    IntelEntity,
    IntelGroupRead,
    IntelRecord,
    IntelStanding,
)
from structures.models import EveStructure

FRIEND, FRENEMY, DEVELOPING, ENEMY, PET, UNSAVED = range(99000921, 99000927)
# For the specs of the second round (#4191), one of each for each width.
BARE, BARE_PHONE, NO_STANDING, SPACED = range(99000927, 99000931)
TO_ADD, TO_ADD_PHONE = 99000931, 99000932
# Coalitions (#4278): one that is only read, and two alliances for each width
# to make one of.
TALLOW_FIRST = 99000940
TO_ALLY, TO_ALLY_PHONE = 99000951, 99000961
TALLOW = (
    "Hearthguard Federation",
    "Tallow Street Team",
    "Young Masons Benevolent Association",
    "Lime Kiln",
    "Gull Point",
    "Saddlers",
    "Sons of Birch",
)
AMAMAKE, HUOLA, KOURMONEN, LAMAA = 30002537, 30003067, 30003068, 30003063
FORTIZAR, ATHANOR = 35833, 35835

Kind = IntelRecord.Kind
Audience = IntelRecord.Audience
Purpose = IntelRecord.Purpose


def _group(eve_id: int, name: str, standing: str = "") -> IntelEntity:
    now = timezone.now()
    entity = IntelEntity.objects.create(
        kind=IntelEntity.Kind.ALLIANCE,
        eve_id=eve_id,
        name=name,
        sightings=1,
        # Read already: the page must not queue zKillboard here.
        status=IntelEntity.Status.DONE,
        investigated_at=now,
    )
    if standing:
        IntelStanding.objects.create(entity=entity, standing=standing)
    return entity


def _reported(name, type_id, type_name, system_id, system_name, owner, days):
    EveStructure.objects.create(
        id=1_038_750_000_000 + type_id + days,
        name=name,
        type_id=type_id,
        type_name=type_name,
        system_id=system_id,
        system_name=system_name,
        owner_alliance_name=owner,
        source=EveStructure.SOURCE_REPORTED,
        visibility=EveStructure.VISIBILITY_ALLIANCE,
        reported_at=timezone.now() - timedelta(days=days),
    )


def _kills_read(entity: IntelEntity) -> None:
    """What their kills told us, as intel.standings.evidence stores it."""
    now = timezone.now()

    def finding(key, reason, days_ago=(), type_name="", **fields):
        return {
            "key": key,
            "kind": "structure",
            "reason": reason,
            "score": 50,
            "system_id": LAMAA,
            "system_name": "Lamaa",
            "type_id": None,
            "place": "",
            "pilots": 0,
            "days": 0,
            "name": "",
            "who": "",
            "proof": [
                {
                    "at": (now - timedelta(days=days)).isoformat(),
                    "type_id": fields.get("type_id") or 587,
                    "type_name": type_name,
                    "place": fields.get("place", ""),
                    "location_id": 40190001,
                    "killmail_id": 9000 + days,
                    "other_kind": "alliance",
                    "other_id": FRENEMY,
                    "other_name": "Copper Wake",
                }
                for days in days_ago
            ],
            **fields,
        }

    IntelGroupRead.objects.create(
        entity=entity,
        tried_at=now,
        read_at=now,
        covered_from=now - timedelta(days=40),
        fights_in=[
            {"system_id": HUOLA, "name": "Huola", "kills": 142},
            {"system_id": KOURMONEN, "name": "Kourmonen", "kills": 61},
        ],
        findings=[
            finding(
                "drill:1",
                "drill_lost",
                (12, 50),
                "Metenox Moon Drill",
                type_id=81826,
                place="VII, moon 4",
            ),
            finding(
                "cache:1", "new_ship", kind="ship_cache", pilots=16, days=9
            ),
        ],
    )


def seed_standings(admin: User, fc: User) -> None:
    friend = _group(FRIEND, "Harbor Lights", "friend")
    _group(FRENEMY, "Copper Wake", "frenemy")
    developing = _group(DEVELOPING, "Quiet Orbit", "developing")
    IntelStanding.objects.filter(entity=developing).update(
        talking_about="docking in Huola"
    )
    enemy = _group(ENEMY, "Glass Lantern", "enemy")
    pet = _group(PET, "Little Lantern")
    _group(UNSAVED, "Lantern Choir")
    _group(BARE, "Iron Orchard", "enemy")
    _group(BARE_PHONE, "The Hollow Crown Auxiliary", "enemy")
    _group(SPACED, "T A L L O W", "neutral")
    heard_of = _group(NO_STANDING, "Order of the Paper Kite")
    _group(TO_ADD, "Tin Weather Alliance")
    _group(TO_ADD_PHONE, "Salt Weather Alliance")

    pact = {
        "no_shooting": ["everything"],
        "regions": [],
        "no_warmongering": True,
    }

    def record(entity, kind, audience, by=fc, **fields):
        IntelRecord.objects.create(
            entity=entity,
            kind=kind,
            audience=audience,
            created_by=by,
            **fields,
        )

    everyone, commanders = Audience.ALLIANCE, Audience.FLEET_COMMANDERS
    huola = {"solar_system_id": HUOLA, "system_name": "Huola"}
    kourmonen = {"solar_system_id": KOURMONEN, "system_name": "Kourmonen"}
    record(
        friend,
        Kind.CONTACT,
        everyone,
        character_id=95000921,
        character_name="Wick Harbormaster",
        role="Their diplomat",
        discord_name="wick",
        our_character_name="Member Pilot",
    )
    record(
        friend,
        Kind.AGREEMENT,
        everyone,
        we_promised=pact,
        they_promised=pact,
        blue=True,
        agreed_with="Wick Harbormaster",
    )
    record(
        friend,
        Kind.STAGING,
        everyone,
        solar_system_id=AMAMAKE,
        system_name="Amamake",
        purpose=Purpose.MAIN,
    )
    record(
        heard_of,
        Kind.STAGING,
        commanders,
        purpose=Purpose.MAIN,
        **kourmonen,
    )
    record(
        enemy,
        Kind.STAGING,
        everyone,
        place="Their Fortizar",
        purpose=Purpose.MAIN,
        **huola,
    )
    record(
        enemy,
        Kind.STAGING,
        commanders,
        place="Hidden Keepstar",
        purpose=Purpose.CAPITALS,
        **kourmonen,
    )
    record(
        enemy,
        Kind.SHIP_CACHE,
        commanders,
        ships=[
            {"type_id": 19720, "name": "Revelation", "count": 12},
            {"type_id": 24692, "name": "Abaddon", "count": 40},
        ],
        **huola,
    )
    record(enemy, Kind.NOTE, everyone, text="They form around 19:00.")
    record(enemy, Kind.NOTE, commanders, text="Bridges from the Keepstar.")
    record(
        enemy,
        Kind.NOTE,
        Audience.DIPLOMATS,
        by=admin,
        text="Their leader wants to talk.",
    )
    _reported(
        "Huola - Lamp Room",
        FORTIZAR,
        "Fortizar",
        HUOLA,
        "Huola",
        enemy.name,
        2,
    )
    _reported(
        "Lamaa - Wax Works",
        ATHANOR,
        "Athanor",
        LAMAA,
        "Lamaa",
        enemy.name,
        9,
    )
    _kills_read(enemy)
    bloc = IntelBloc.objects.create(name="Glass Lantern", anchor=enemy)
    IntelAffiliation.objects.create(
        entity=pet,
        bloc=bloc,
        relation=IntelAffiliation.Relation.PET,
        status=IntelAffiliation.Status.SUGGESTED,
        source=IntelAffiliation.Source.MANUAL,
        confidence=0.8,
        evidence={"share": 0.62},
        first_month=timezone.now().date().replace(month=1, day=1),
    )
    _seed_coalition(fc)
    for first, names in (
        (TO_ALLY, ("Slate Society", "Greenway")),
        (TO_ALLY_PHONE, ("Silver Grove", "Duskfall")),
    ):
        _seed_partners(first, *names)


def _seed_coalition(fc: User) -> None:
    league = IntelEntity.objects.create(
        kind=IntelEntity.Kind.COALITION, eve_id=-1, name="The Birch League"
    )
    league.eve_id = league.pk
    league.save(update_fields=["eve_id"])
    IntelStanding.objects.create(entity=league, standing="frenemy")
    for position, name in enumerate(TALLOW):
        IntelCoalitionMember.objects.create(
            coalition=league,
            entity=_group(TALLOW_FIRST + position, name),
            position=position,
        )
    IntelRecord.objects.create(
        entity=league,
        kind=Kind.AGREEMENT,
        audience=Audience.ALLIANCE,
        created_by=fc,
        agreed_with="Kael Ordane",
        we_promised={
            "no_shooting": ["xl_structures", "l_structures"],
            "regions": [],
            "no_warmongering": False,
        },
        they_promised={
            "no_shooting": ["drills", "miners"],
            "regions": [],
            "no_warmongering": True,
        },
    )


def _seed_partners(first: int, name: str, partner: str) -> None:
    """Two alliances that fly together."""
    entity = _group(first, name, "neutral")
    IntelAffiliation.objects.create(
        entity=_group(first + 1, partner),
        bloc=IntelBloc.objects.create(name=name, anchor=entity),
        relation=IntelAffiliation.Relation.ALLY,
        status=IntelAffiliation.Status.CONFIRMED,
        source=IntelAffiliation.Source.MANUAL,
        confidence=0.9,
        evidence={"share": 0.76},
    )
