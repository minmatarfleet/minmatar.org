"""A pilot with ships and fitting items nobody uses, for the Assets pages
(#3880), called by seed_e2e.

The Typhoon is a doctrine ship already, from the ship orders seed. The pages
are superusers only for now, so the pilot is one. They are apart
from the admin, who owns no capital in other specs. Every pilot and price is
made up.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveMarketPrice, EveType

from discord.models import DiscordUser
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterAsset,
    EveCharacterSyncState,
    EveCorporation,
    EveLocation,
)
from idle_assets.models import AssetAsk, AssetOrganizer
from industry.models import CharacterStock
from market.models import FittingBuyOrder, FittingBuyOrderItem

HOARDER_ID = 38800
CHARACTER_ID = 388000
CORPORATION_ID = 98003880
MILLION = 1_000_000

HEK, DAL, FRARN, UNREADABLE = (
    1038800000001,
    1038800000002,
    1038800000003,
    1038800000009,
)
PLACES = (
    (HEK, 30002053, "Hek", "Hek VIII - Moon 12 - Boundless Creation Factory"),
    (DAL, 30002526, "Dal", "Dal VI - Moon 1 - Brutor Tribe Bureau"),
    (FRARN, 30002512, "Frarn", "Frarn - E2E Fortizar"),
)
# type, name, group, group's name, price in millions
SHIPS = {
    "revelation": (19720, "Revelation", 485, "Dreadnought", 3_100),
    "typhoon": (644, "Typhoon", 27, "Battleship", 210),
    "drake": (24698, "Drake", 419, "Combat Battlecruiser", 62),
    "stabber": (622, "Stabber", 26, "Cruiser", 14),
    "rifter": (587, "Rifter", 25, "Frigate", 1),
    "aeon": (23919, "Aeon", 659, "Supercarrier", 24_000),
}
OWNS = (
    ("revelation", FRARN, 1, False),
    ("typhoon", HEK, 2, False),
    ("drake", HEK, 3, False),
    ("stabber", HEK, 1, False),
    ("drake", DAL, 1, False),
    ("rifter", DAL, 4, False),
    ("stabber", DAL, 6, True),
    ("drake", UNREADABLE, 1, False),
    ("aeon", UNREADABLE, 1, False),
)
MODULES = {
    "neut": (
        12271,
        "Heavy Energy Neutralizer II",
        71,
        "Energy Neutralizer",
        4,
    ),
    "drones": (2446, "Ogre II", 100, "Combat Drone", 1),
}


def _types(rows: dict, category_id: int, category_name: str) -> None:
    category, _ = EveCategory.objects.get_or_create(
        id=category_id, defaults={"name": category_name, "published": True}
    )
    for type_id, name, group_id, group_name, price in rows.values():
        group, _ = EveGroup.objects.get_or_create(
            id=group_id,
            defaults={
                "name": group_name,
                "published": True,
                "eve_category": category,
            },
        )
        # Another seed may have made the type without its group.
        EveType.objects.update_or_create(
            id=type_id,
            defaults={
                "name": name,
                "published": True,
                "eve_group": group,
                "packaged_volume": 50_000,
            },
        )
        EveMarketPrice.objects.update_or_create(
            eve_type_id=type_id,
            defaults={
                "average_price": price * MILLION,
                "adjusted_price": price * MILLION,
            },
        )


def _pilot(number: int, name: str, corporation: EveCorporation):
    """A superuser with a main: nobody else gets into the pages, or a message
    about them, while they are hidden."""
    user = User.objects.create(
        id=HOARDER_ID + number, username=name, is_superuser=True
    )
    DiscordUser.objects.create(
        id=900000000000000000 + user.id, user=user, discord_tag=f"{name}#0"
    )
    character = EveCharacter.objects.create(
        character_id=CHARACTER_ID + number,
        character_name=f"{name} Pilot",
        user=user,
        corporation_id=corporation.corporation_id,
        alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
    )
    set_primary_character(user, character)
    return user, character


def _own(character: EveCharacter, ship: str, location_id: int, count: int):
    for number in range(count):
        EveCharacterAsset.objects.create(
            character=character,
            type_id=SHIPS[ship][0],
            type_name=SHIPS[ship][1],
            item_id=character.character_id * 1000
            + location_id % 10 * 100
            + SHIPS[ship][0] % 10 * 10
            + number,
            location_id=location_id,
            location_name="",
            root_location_id=location_id,
            here_since=timezone.now(),
        )


def _others(corporation: EveCorporation, hoarder: User) -> None:
    """Pilots for the Corporation and Alliance tabs."""
    for number, name in enumerate(("Stasher", "Keeper"), start=1):
        _, character = _pilot(number, name, corporation)
        _own(character, "revelation", FRARN, number)
        _own(character, "typhoon", DAL, 1)
        CharacterStock.objects.create(
            character=character,
            location_id=HEK,
            type_id=MODULES["neut"][0],
            quantity=20,
        )
    AssetOrganizer.objects.create(user_id=HOARDER_ID + 1, added_by=hoarder)


def seed_idle_assets(buyer: User) -> User:
    corporation = EveCorporation.objects.create(
        corporation_id=CORPORATION_ID,
        name="E2E Hoarders",
        ticker="E2EH",
        alliance=EveAlliance.objects.get(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID
        ),
    )
    hoarder, character = _pilot(0, "Hoarder", corporation)
    corporation.directors.add(character)
    EveCharacterSyncState.objects.create(
        character=character,
        section="assets",
        synced_at=timezone.now(),
        next_due_at=timezone.now() + timedelta(days=1),
    )
    for location_id, system_id, system, name in PLACES:
        EveLocation.objects.create(
            location_id=location_id,
            location_name=name,
            short_name=system,
            solar_system_id=system_id,
            solar_system_name=system,
        )
    _types(SHIPS, 6, "Ship")
    _types(MODULES, 7, "Module")

    item_id = 3880000
    for ship, location_id, count, in_safety in OWNS:
        for _ in range(count):
            item_id += 1
            EveCharacterAsset.objects.create(
                character=character,
                type_id=SHIPS[ship][0],
                type_name=SHIPS[ship][1],
                item_id=item_id,
                location_id=location_id,
                location_name="",
                root_location_id=location_id,
                in_asset_safety=in_safety,
                here_since=timezone.now(),
            )

    order = FittingBuyOrder.objects.create(owner=buyer, stock_paste="")
    for module, have, need in (("neut", 18, 60), ("drones", 40, 25)):
        type_id = MODULES[module][0]
        FittingBuyOrderItem.objects.create(
            order=order, eve_type_id=type_id, needed_qty=need, buy_qty=need
        )
        CharacterStock.objects.create(
            character=character,
            location_id=HEK,
            type_id=type_id,
            quantity=have,
        )
    _others(corporation, hoarder)
    AssetAsk.objects.create(
        pilot=hoarder,
        asked_by=buyer,
        kind=AssetAsk.Kind.SHIP,
        type_id=SHIPS["revelation"][0],
        type_name=SHIPS["revelation"][1],
        count=1,
        from_location_id=FRARN,
        note="Dread fleet on Saturday. I can light the cynos.",
    )
    return hoarder
