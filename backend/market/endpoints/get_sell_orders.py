from collections import defaultdict

from ninja import Router
from pydantic import BaseModel

from django.db.models import Min, Sum

from eveonline.models import EveLocation
from eveuniverse.models import EveType

from market.endpoints.cache import get_cached
from market.helpers.pricing import baseline_book, get_prices_by_type_id
from market.helpers.public_markets import public_market_ids
from market.models.contract import EveMarketContractExpectation
from market.models.item import (
    EveMarketFittingExpectation,
    EveMarketItemExpectation,
    EveMarketItemOrder,
    get_effective_item_expectations_bulk,
)

router = Router(tags=["Market"])


def _baseline_prices_by_name(type_info: dict) -> dict[str, float]:
    """Jita/Forge guide prices keyed by item name for known sell-order types."""
    id_to_name = {
        int(info[0]): name
        for name, info in type_info.items()
        if info[0] is not None
    }
    if not id_to_name:
        return {}
    by_id = get_prices_by_type_id(list(id_to_name))
    return {
        id_to_name[type_id]: float(price)
        for type_id, price in by_id.items()
        if type_id in id_to_name
    }


def _get_baseline_location_prices(
    type_info: dict,
) -> dict[str, tuple[float | None, float | None, float | None]]:
    """
    Sell, buy, split per item name at the price_baseline location
    (EveMarketItemLocationPrice), for the types this response renders.
    """
    id_to_name = {
        info[0]: name
        for name, info in type_info.items()
        if info[0] is not None
    }
    return {
        id_to_name[type_id]: (
            float(row.sell) if row.sell is not None else None,
            float(row.buy) if row.buy is not None else None,
            float(row.split) if row.split is not None else None,
        )
        for type_id, row in baseline_book(id_to_name).items()
        if type_id in id_to_name
    }


class SellOrderItemResponse(BaseModel):
    item_name: str
    type_id: int | None
    category_id: int | None
    category_name: str
    group_id: int | None
    group_name: str
    expected_quantity: int
    current_quantity: int
    fulfilled: bool
    issuer_ids: list[int]
    current_lowest_price: float | None
    baseline_price: float | None
    baseline_sell_price: float | None
    baseline_buy_price: float | None
    baseline_split_price: float | None


class SellOrderLocationResponse(BaseModel):
    location_id: int
    location_name: str
    short_name: str
    is_price_baseline: bool
    items: list[SellOrderItemResponse]


def _bulk_current_stock_by_location(location_pks):
    stock_by_location = defaultdict(dict)
    for row in (
        EveMarketItemOrder.objects.filter(
            location_id__in=location_pks, is_buy_order=False
        )
        .values("location_id", "item__name")
        .annotate(total=Sum("quantity"))
    ):
        stock_by_location[row["location_id"]][row["item__name"]] = row["total"]
    return stock_by_location


def _bulk_lowest_prices_by_location(location_pks):
    lowest_by_location = defaultdict(dict)
    for row in (
        EveMarketItemOrder.objects.filter(
            location_id__in=location_pks, is_buy_order=False
        )
        .values("location_id", "item__name")
        .annotate(lowest=Min("price"))
    ):
        lowest_by_location[row["location_id"]][row["item__name"]] = row[
            "lowest"
        ]
    return lowest_by_location


def _bulk_issuers_by_location(location_pks):
    issuers_by_location = defaultdict(lambda: defaultdict(list))
    for location_id, item_name, issuer_id in (
        EveMarketItemOrder.objects.filter(
            location_id__in=location_pks,
            is_buy_order=False,
            issuer_external_id__isnull=False,
        )
        .distinct()
        .values_list("location_id", "item__name", "issuer_external_id")
    ):
        issuer_id_int = int(issuer_id)
        issuer_list = issuers_by_location[location_id][item_name]
        if issuer_id_int not in issuer_list:
            issuer_list.append(issuer_id_int)
    return issuers_by_location


@router.get(
    "/sell-orders",
    description="Get sell order expectations and current stock per location",
    response=list[SellOrderLocationResponse],
)
@get_cached(
    key_suffix=lambda req, location_id=None: f"sell-orders:{location_id or 'all'}"
)
def get_sell_orders(request, location_id: int | None = None):
    if location_id is not None:
        locations = EveLocation.objects.filter(
            location_id=location_id, market_active=True
        )
    else:
        item_location_ids = set(
            EveMarketItemExpectation.objects.values_list(
                "location_id", flat=True
            )
        )
        fitting_location_ids = set(
            EveMarketFittingExpectation.objects.values_list(
                "location_id", flat=True
            )
        )
        contract_location_ids = set(
            EveMarketContractExpectation.objects.values_list(
                "location_id", flat=True
            )
        )
        all_ids = (
            item_location_ids | fitting_location_ids | contract_location_ids
        )
        locations = EveLocation.objects.filter(
            location_id__in=all_ids, market_active=True
        ).order_by("location_name")

    shown = public_market_ids(loc.location_id for loc in locations)
    location_list = [loc for loc in locations if loc.location_id in shown]
    if not location_list:
        return []

    location_pks = [location.pk for location in location_list]
    effective_by_location = get_effective_item_expectations_bulk(location_list)
    current_stock_by_location = _bulk_current_stock_by_location(location_pks)
    lowest_prices_by_location = _bulk_lowest_prices_by_location(location_pks)
    issuers_by_location = _bulk_issuers_by_location(location_pks)

    all_item_names = set()
    for location_pk in location_pks:
        effective = effective_by_location.get(location_pk, {})
        current_stock = current_stock_by_location.get(location_pk, {})
        all_item_names |= set(effective.keys()) | set(current_stock.keys())

    type_info = dict(
        (row[0], (row[1], row[2], row[3] or "", row[4], row[5] or ""))
        for row in EveType.objects.filter(name__in=all_item_names).values_list(
            "name",
            "id",
            "eve_group__eve_category_id",
            "eve_group__eve_category__name",
            "eve_group_id",
            "eve_group__name",
        )
    )
    baseline_prices = _baseline_prices_by_name(type_info)
    baseline_location_prices = _get_baseline_location_prices(type_info)

    results = []
    for location in location_list:
        effective = effective_by_location.get(location.pk, {})
        current_stock = current_stock_by_location.get(location.pk, {})
        lowest_prices = lowest_prices_by_location.get(location.pk, {})
        issuers_by_name = issuers_by_location.get(location.pk, {})

        all_names_for_location = set(effective.keys()) | set(
            current_stock.keys()
        )
        items = []
        for name in sorted(all_names_for_location):
            expected = effective.get(name, 0)
            current = current_stock.get(name, 0)
            type_id, category_id, category_name, group_id, group_name = (
                type_info.get(name, (None, None, "", None, ""))
            )
            lp = lowest_prices.get(name)
            bp = baseline_prices.get(name)
            blp = baseline_location_prices.get(name)
            baseline_sell, baseline_buy, baseline_split = (
                blp if blp else (None, None, None)
            )
            items.append(
                SellOrderItemResponse(
                    item_name=name,
                    type_id=type_id,
                    category_id=category_id,
                    category_name=category_name,
                    group_id=group_id,
                    group_name=group_name,
                    expected_quantity=expected,
                    current_quantity=current,
                    fulfilled=current >= expected if expected > 0 else True,
                    issuer_ids=issuers_by_name.get(name, []),
                    current_lowest_price=float(lp) if lp is not None else None,
                    baseline_price=float(bp) if bp is not None else None,
                    baseline_sell_price=baseline_sell,
                    baseline_buy_price=baseline_buy,
                    baseline_split_price=baseline_split,
                )
            )

        results.append(
            SellOrderLocationResponse(
                location_id=location.location_id,
                location_name=location.location_name,
                short_name=location.short_name,
                is_price_baseline=location.price_baseline,
                items=items,
            )
        )

    return results
