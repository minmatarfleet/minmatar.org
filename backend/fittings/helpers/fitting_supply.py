"""Where a fit is for sale on contract, and the lowest price
(GET /api/fittings/{id}/supply)."""

from __future__ import annotations

from django.db.models import Count, Min, Q

from fittings.helpers.doctrine_places import place_name
from fittings.models import EveFitting
from market.helpers.contract_stock import outstanding_stock_q
from market.models import EveMarketContract
from structures.stagings import stagings_for


def fitting_supply(fitting: EveFitting, user) -> list[dict]:
    """The home staging, then the deployments this viewer may know about
    (structures.stagings), with what is for sale in each."""
    stagings = stagings_for(user)
    places = [
        *([("home", stagings.home)] if stagings.home else []),
        *(("deployed", row) for row in stagings.deployments),
    ]
    stock = {
        row["location_id"]: row
        for row in EveMarketContract.objects.filter(
            outstanding_stock_q(),
            fitting=fitting,
            location_id__in=[row["location_id"] for _, row in places],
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
        }
        for kind, place in places
    ]
