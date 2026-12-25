from eveuniverse.models import EveType
from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from freight.ships.rules import assets_seen
from idle_assets.endpoints.common import (
    ask_rows,
    hangar_row,
    is_private,
    sale_row,
    used_on,
)
from idle_assets.endpoints.schemas import (
    AssetKind,
    AssetToBring,
    IdleAssetsResponse,
    NeededAsset,
    NeededAssetsContract,
)
from idle_assets.helpers.access import denied
from idle_assets.helpers.export_contracts import BOUGHT
from idle_assets.helpers.exports import my_offers, my_sales, selling_at
from idle_assets.helpers.items import needed_items
from idle_assets.helpers.mine import idle_ships
from idle_assets.helpers.places import places
from idle_assets.helpers.ships import CAPITAL_GROUP_IDS
from idle_assets.models import AssetOrganizer
from industry.helpers.freight_costs import eve_type_volume_m3

router = Router(tags=["Idle assets"])


@router.get(
    "/mine",
    response={200: IdleAssetsResponse, 403: ErrorResponse},
    auth=AuthBearer(),
    summary="The pilot's own idle ships and items somebody waits for",
)
def get_mine(request):
    refused = denied(request.user)
    if refused:
        return refused
    bring, hangars = idle_ships(request.user)
    items, contracts = needed_items(request.user)
    volumes = {
        eve_type.id: eve_type_volume_m3(eve_type)
        for eve_type in EveType.objects.filter(
            id__in={card.ship.kind.type_id for card in bring}
        )
    }
    sales = my_sales(request.user)
    offers = my_offers(request.user, selling_at(sales))
    selling = [sale for sale in sales if sale[1].state != BOUGHT]
    # Only where somebody buys. The rest is in the list of all ships.
    waiting = {sale[0].invite.offer.location_id for sale in selling}
    shown = [
        hangar
        for location_id, hangar in hangars.items()
        if location_id in waiting | set(offers)
    ]
    shown.sort(key=lambda hangar: -hangar.worth)
    # Contracted ships leave the pilot's assets, and one they fly again isn't
    # idle: the contract still has to show.
    elsewhere = [
        sale
        for sale in selling
        if sale[0].invite.offer.location_id not in hangars
    ]
    stations = places(sale[0].invite.offer.location_id for sale in elsewhere)
    return IdleAssetsResponse(
        assets_seen=assets_seen(request.user),
        private=is_private(request.user),
        organizers=AssetOrganizer.objects.count(),
        asks=ask_rows(request.user),
        bring=[
            AssetToBring(
                type_id=card.ship.kind.type_id,
                type_name=card.ship.kind.name,
                count=card.ship.count,
                character_id=card.ship.character_id,
                character_name=card.ship.character_name,
                from_system_id=card.ship.place.system_id,
                from_system=card.ship.place.system_name,
                to_location_id=card.to.location_id,
                to_system_id=card.to.system_id,
                to_system=card.to.name,
                is_capital=card.ship.kind.group_id in CAPITAL_GROUP_IDS,
                m3=int(
                    volumes.get(card.ship.kind.type_id, 0) * card.ship.count
                ),
                worth=card.ship.worth,
                last_used=used_on(card.ship.use),
            )
            for card in bring
        ],
        items=[
            NeededAsset(
                type_id=item.type_id,
                type_name=item.type_name,
                have=item.have,
                need=item.need,
                isk=item.isk,
            )
            for item in items
        ],
        item_contracts=[
            NeededAssetsContract(
                character_id=sale.character_id,
                character_name=sale.character_name,
                buyer_id=sale.buyer_id,
                buyer_name=sale.buyer_name,
                station=sale.place.full_name,
                items=[
                    AssetKind(type_id=type_id, type_name=name, count=units)
                    for type_id, name, units in sale.lines
                ],
                isk=sale.isk,
            )
            for sale in contracts
        ],
        sales=[
            sale_row(
                sale,
                stations[sale[0].invite.offer.location_id].full_name or "",
            )
            for sale in elsewhere
        ],
        hangars=[hangar_row(hangar, offers, selling) for hangar in shown],
    )
