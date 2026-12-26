"""Where a fit is for sale, on contract and in parts on the market, and from
how much (GET /api/fittings/{id}/supply)."""

from __future__ import annotations

from collections import defaultdict

from django.db.models import Count, Min, Q
from eveuniverse.models import EveType

from eveonline.models import EveLocation
from fittings.eft import item_quantities
from fittings.helpers.doctrine_places import place_name
from fittings.models import EveFitting
from market.helpers.contract_stock import outstanding_stock_q
from market.models import EveMarketContract, EveMarketItemOrder
from structures.stagings import stagings_for


def _cost(book: list[tuple[int, float]], need: int) -> float:
    """What ``need`` units cost, cheapest orders first."""
    cost = 0.0
    for quantity, price in book:
        taken = min(quantity, need)
        cost += taken * price
        need -= taken
        if not need:
            break
    return cost


def _market_supply(
    fitting: EveFitting, location_ids: list[int]
) -> dict[int, dict]:
    """How many whole fits (hull, modules and cargo) the sell orders in each
    market cover. A market we don't track is left out: we can't tell."""
    names = item_quantities(fitting.eft_format)
    tracked = list(
        EveLocation.objects.filter(
            location_id__in=location_ids, market_active=True
        ).values_list("location_id", flat=True)
    )
    if not names or not tracked:
        return {}
    type_ids = dict(
        EveType.objects.filter(name__in=names).values_list("name", "id")
    )
    books: dict[tuple[int, int], list] = defaultdict(list)
    for location_id, type_id, quantity, price in (
        EveMarketItemOrder.objects.filter(
            location_id__in=tracked,
            item_id__in=type_ids.values(),
            is_buy_order=False,
        )
        .order_by("price")
        .values_list("location_id", "item_id", "quantity", "price")
    ):
        books[location_id, type_id].append((quantity, float(price)))

    result = {}
    for location_id in tracked:
        # A name we don't know has no orders, so its item is missing.
        parts = [
            (books.get((location_id, type_ids.get(name)), []), need)
            for name, need in names.items()
        ]
        copies = [sum(q for q, _ in book) // need for book, need in parts]
        fits = min(copies)
        result[location_id] = {
            "for_sale": fits,
            "lowest_price": (
                round(sum(_cost(book, need) for book, need in parts), 2)
                if fits
                else None
            ),
            "items_listed": sum(1 for count in copies if count),
            "items_total": len(parts),
        }
    return result


def fitting_supply(fitting: EveFitting, user) -> list[dict]:
    """The home staging, then the deployments this viewer may know about
    (structures.stagings), with what is for sale in each."""
    stagings = stagings_for(user)
    places = [
        *([("home", stagings.home)] if stagings.home else []),
        *(("deployed", row) for row in stagings.deployments),
    ]
    location_ids = [row["location_id"] for _, row in places]
    market = _market_supply(fitting, location_ids)
    stock = {
        row["location_id"]: row
        for row in EveMarketContract.objects.filter(
            outstanding_stock_q(),
            fitting=fitting,
            location_id__in=location_ids,
        ).values("location_id")
        # A contract asking nothing is a hand-over, not a price.
        .annotate(
            count=Count("pk"), lowest=Min("price", filter=Q(price__gt=0))
        ).order_by()
    }
    return [
        {
            "location_id": place["location_id"],
            "name": place_name(place["name"]) or place["name"],
            "kind": kind,
            "for_sale": stock.get(place["location_id"], {}).get("count", 0),
            "lowest_price": stock.get(place["location_id"], {}).get("lowest"),
            "market": market.get(place["location_id"]),
        }
        for kind, place in places
    ]
