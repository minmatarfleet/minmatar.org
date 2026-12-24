"""A pilot with ships and fitting items nobody uses, for the Assets pages
(#3880), called by seed_e2e.

The pages are superusers only for now, so the pilot is one. They are apart
from the admin, who owns no capital in other specs. Every pilot and price is
made up.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveMarketPrice, EveType

from discord.models import DiscordUser
from eveonline.helpers.characters import set_primary_character
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterSyncState,
    EveLocation,
)
from fittings.models import EveDoctrine, EveDoctrineFitting, EveFitting
from industry.models import CharacterStock
from market.models import FittingBuyOrder, FittingBuyOrderItem

HOARDER_ID = 38800
CHARACTER_ID = 388000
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


def seed_idle_assets(buyer: User) -> User:
    hoarder = User.objects.create(
        id=HOARDER_ID, username="Hoarder", is_superuser=True
    )
    DiscordUser.objects.create(
        id=900000000000000000 + hoarder.id,
        user=hoarder,
        discord_tag="Hoarder#0",
    )
    character = EveCharacter.objects.create(
        character_id=CHARACTER_ID, character_name="Hoarder Pilot", user=hoarder
    )
    set_primary_character(hoarder, character)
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

    doctrine = EveDoctrine.objects.create(
        name="E2E Typhoons", type="strategic", description="For idle assets"
    )
    EveDoctrineFitting.objects.create(
        doctrine=doctrine,
        fitting=EveFitting.objects.create(
            name="[E2E] Typhoon",
            ship_id=SHIPS["typhoon"][0],
            description="For idle assets",
            eft_format="[Typhoon, [E2E] Typhoon]",
        ),
        role="primary",
    )

    order = FittingBuyOrder.objects.create(owner=buyer)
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
    return hoarder
