"""How the endpoints put places and hangars into their answers."""

from idle_assets.endpoints.schemas import (
    AssetCharacter,
    AssetHangar,
    AssetKind,
    AssetPlace,
)
from idle_assets.helpers.mine import Hangar
from idle_assets.models import PrivateAssets


def is_private(user) -> bool:
    return PrivateAssets.objects.filter(user=user).exists()


def hangar_row(hangar: Hangar) -> AssetHangar:
    characters = {
        ship.character_id: ship.character_name for ship in hangar.ships
    }
    return AssetHangar(
        place=AssetPlace(
            location_id=hangar.place.location_id,
            system_name=hangar.place.system_name,
            station=hangar.place.station,
        ),
        kinds=[
            AssetKind(type_id=type_id, type_name=name, count=count)
            for type_id, name, count in hangar.kinds()
        ],
        ships=len(hangar.ships),
        characters=[
            AssetCharacter(character_id=character_id, character_name=name)
            for character_id, name in sorted(
                characters.items(), key=lambda row: row[1]
            )
        ],
        worth=hangar.worth,
        in_asset_safety=hangar.in_asset_safety,
        to_free=hangar.to_free,
    )
