"""How the Exports endpoints describe an offer to its hauler."""

from collections import Counter, defaultdict

from eveuniverse.models import EveType

from eveonline.helpers.characters.identity import primary_refs_for_users
from idle_assets.endpoints.schemas import (
    AssetKind,
    ExportOfferResponse,
    ExportOfferSummary,
    ExportSeller,
)
from idle_assets.helpers.export_contracts import BOUGHT, READY, SAID_YES
from idle_assets.helpers.exports import is_open, rounded_pilots
from idle_assets.helpers.places import Place
from idle_assets.models import ExportContract, ExportOffer
from industry.helpers.freight_costs import eve_type_volume_m3
from industry.helpers.plan_costing import DEFAULT_SALES_TAX_RATE
from market.helpers.pricing import get_prices_by_type_id

Sales = list[tuple[ExportContract, str]]


def summary(
    offer: ExportOffer, place: Place, asked: int, sales: Sales
) -> ExportOfferSummary:
    return ExportOfferSummary(
        offer_id=offer.pk,
        system_name=place.system_name or "",
        station=place.station or "",
        percent=offer.percent,
        until=offer.until.date(),
        is_open=is_open(offer),
        asked=rounded_pilots(asked),
        selling=len({row.invite.pilot_id for row, _ in sales}),
    )


def _ships(rows) -> Counter:
    out: Counter = Counter()
    for row in rows:
        for ship in row.ships.all():
            out[ship.type_id] += ship.count
    return out


def _state(states: list[str]) -> str:
    """The pilot's contract that is furthest behind."""
    return next(
        state for state in (SAID_YES, READY, BOUGHT) if state in states
    )


def detail(
    offer: ExportOffer, place: Place, asked: int, sales: Sales
) -> ExportOfferResponse:
    ships = _ships([row for row, _ in sales])
    volumes = {
        eve_type.id: eve_type_volume_m3(eve_type)
        for eve_type in EveType.objects.filter(id__in=list(ships))
    }
    names = {
        ship.type_id: ship.type_name
        for row, _ in sales
        for ship in row.ships.all()
    }
    prices = get_prices_by_type_id(sorted(ships))
    by_pilot: dict[int, Sales] = defaultdict(list)
    for row, state in sales:
        by_pilot[row.invite.pilot_id].append((row, state))
    mains = primary_refs_for_users(set(by_pilot))

    def m3(counts: Counter) -> int:
        return int(
            sum(volumes.get(key, 0) * count for key, count in counts.items())
        )

    sellers = []
    for user_id, theirs in by_pilot.items():
        character = theirs[0][0].character
        pilot_id, name = mains.get(
            user_id, (character.character_id, character.character_name)
        )
        counts = _ships([row for row, _ in theirs])
        sellers.append(
            ExportSeller(
                pilot_id=pilot_id,
                pilot_name=name,
                ships=counts.total(),
                m3=m3(counts),
                isk=sum(row.price for row, _ in theirs),
                state=_state([state for _, state in theirs]),
            )
        )
    pays = sum(row.price for row, _ in sales)
    sells = sum(prices.get(key, 0) * count for key, count in ships.items())
    return ExportOfferResponse(
        **summary(offer, place, asked, sales).dict(),
        budget=offer.budget,
        pays=pays,
        m3=m3(ships),
        makes=int(sells * (1 - DEFAULT_SALES_TAX_RATE)) - pays,
        sellers=sorted(
            sellers, key=lambda row: (row.state == SAID_YES, -row.isk)
        ),
        ships=[
            AssetKind(type_id=key, type_name=names[key], count=count)
            for key, count in sorted(
                ships.items(), key=lambda row: names[row[0]]
            )
        ],
    )
