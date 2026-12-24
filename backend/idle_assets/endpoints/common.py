"""How the endpoints put places and hangars into their answers."""

from typing import Iterable

from app.errors import ErrorResponse
from eveonline.helpers.characters.identity import primary_refs_for_users
from idle_assets.endpoints.schemas import (
    AssetAskRow,
    AssetCharacter,
    AssetHangar,
    AssetKind,
    AssetOffer,
    AssetOfferShip,
    AssetPilot,
    AssetPlace,
    AssetSaleContract,
    AssetStaging,
)
from idle_assets.helpers.asks import open_asks
from idle_assets.helpers.export_contracts import READY
from idle_assets.helpers.exports import MyOffer, price
from idle_assets.helpers.mine import Hangar
from idle_assets.helpers.others import PilotRow
from idle_assets.helpers.places import (
    Place,
    Stagings,
    places,
    viewer_stagings,
)
from idle_assets.models import ExportContract, PrivateAssets

# The same for what doesn't exist and what this person may not see.
NOT_FOUND = ErrorResponse(detail="Not found")


def place_row(place: Place) -> AssetPlace:
    return AssetPlace(
        location_id=place.location_id,
        system_name=place.system_name,
        station=place.station,
    )


def staging_rows(stagings: Stagings) -> list[AssetStaging]:
    return [
        AssetStaging(location_id=staging.location_id, name=staging.name)
        for staging in stagings.all
    ]


def pilot_row(row: PilotRow) -> AssetPilot:
    return AssetPilot(
        user_id=row.pile.user_id,
        type_id=row.pile.type_id,
        location_id=row.pile.location_id,
        pilot_id=row.pilot_id,
        pilot_name=row.pilot_name,
        type_name=row.type_name,
        count=row.pile.count,
        system_name=row.place.system_name,
        last_flown=row.last_flown.date() if row.last_flown else None,
        answer=row.answer,
    )


def ask_rows(user) -> list[AssetAskRow]:
    """What the pilot is asked for now."""
    asks = open_asks(user)
    if not asks:
        return []
    found = places({ask.from_location_id for ask in asks})
    # Only what the pilot may know themselves, not what the sender knew.
    names = {row.location_id: row.name for row in viewer_stagings(user).all}
    mains = primary_refs_for_users({ask.asked_by_id for ask in asks})
    return [
        AssetAskRow(
            id=ask.pk,
            kind=ask.kind,
            type_id=ask.type_id,
            type_name=ask.type_name,
            count=ask.count,
            from_system=found[ask.from_location_id].system_name,
            to_system=names.get(ask.to_location_id),
            note=ask.note,
            asked_by_id=mains.get(ask.asked_by_id, (0, ""))[0],
            asked_by=mains.get(ask.asked_by_id, (0, "An organizer"))[1],
        )
        for ask in asks
    ]


def is_private(user) -> bool:
    return PrivateAssets.objects.filter(user=user).exists()


def offer_row(mine: MyOffer) -> AssetOffer:
    kinds: dict[int, AssetOfferShip] = {}
    for lot in mine.ships:
        row = kinds.setdefault(
            lot.type_id,
            AssetOfferShip(
                type_id=lot.type_id, type_name=lot.type_name, count=0, isk=0
            ),
        )
        row.count += lot.count
        row.isk += price(lot, mine.offer.percent)
    return AssetOffer(
        offer_id=mine.offer.pk,
        buyer_id=mine.offer.buyer.character_id,
        buyer_name=mine.offer.buyer.character_name,
        percent=mine.offer.percent,
        until=mine.offer.until.date(),
        isk=mine.isk,
        ships=sorted(
            kinds.values(), key=lambda row: (-row.isk, row.type_name)
        ),
    )


def sale_row(
    row: ExportContract, state: str, station: str
) -> AssetSaleContract:
    buyer = row.invite.offer.buyer
    return AssetSaleContract(
        character_id=row.character.character_id,
        character_name=row.character.character_name,
        buyer_id=buyer.character_id,
        buyer_name=buyer.character_name,
        station=station,
        isk=row.price,
        ships=[
            AssetKind(
                type_id=ship.type_id,
                type_name=ship.type_name,
                count=ship.count,
            )
            for ship in row.ships.all()
        ],
        ready=state == READY,
    )


def hangar_row(
    hangar: Hangar,
    offers: dict[int, MyOffer] | None = None,
    sales: Iterable[tuple[ExportContract, str]] = (),
) -> AssetHangar:
    location_id = hangar.place.location_id
    # A wrap has to be freed before it can be sold.
    offer = None if hangar.in_asset_safety else (offers or {}).get(location_id)
    characters = {
        ship.character_id: ship.character_name for ship in hangar.ships
    }
    return AssetHangar(
        place=place_row(hangar.place),
        kinds=[
            AssetKind(type_id=type_id, type_name=name, count=count)
            for type_id, name, count in hangar.kinds()
        ],
        ships=hangar.count,
        characters=[
            AssetCharacter(character_id=character_id, character_name=name)
            for character_id, name in sorted(
                characters.items(), key=lambda row: row[1]
            )
        ],
        worth=hangar.worth,
        in_asset_safety=hangar.in_asset_safety,
        to_free=hangar.to_free,
        offer=offer_row(offer) if offer else None,
        sale=[
            sale_row(row, state, hangar.place.full_name or "")
            for row, state in sales
            if row.invite.offer.location_id == location_id
            and not hangar.in_asset_safety
        ],
    )
