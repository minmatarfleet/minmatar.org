"""How much ISK each supply chain product moves, and by which way.

- Market: sales inferred from the sell orders we sync, so they can be low.
- Contracts: finished contracts at their full price, fit included. A contract
  with several hulls splits its price by what the hulls are worth. One that
  was accepted before we read its items counts as the hull its fit is for.
- Orders: delivered order lines at the agreed price, or the market price when
  none was agreed. The contract that handed them over isn't counted again.
- Builds: what our finished jobs used at blueprint amounts (material savings
  aren't known), at the market price.
- Buyback: what pilots sold to buyback, at the market price. Ore counts as
  the minerals it refines to.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from django.db.models import Sum

from buyback.models import BuybackLedgerEntry, EveBuybackSettings
from eveuniverse.models import (
    EveIndustryActivityMaterial,
    EveIndustryActivityProduct,
    EveType,
    EveTypeMaterial,
)
from industry.helpers.build_planner import CATEGORY_SHIP
from industry.helpers.compressed_ore import (
    ice_reprocessing_yields,
    ore_reprocessing_yields,
)
from industry.helpers.order_handovers import (
    FinishedContract,
    handover_contract_ids,
)
from industry.helpers.ore_variants import split_ore_variant
from industry.helpers.product_kinds import (
    BUILDS,
    BUYBACK,
    CATEGORY_ASTEROID,
    COMPONENTS,
    CONTRACTS,
    GROUP_ICE,
    MARKET,
    MATERIALS,
    ORDERS,
    SHIPS,
    WAYS,
)
from industry.helpers.stored_data import stored_data
from industry.models import IndustryOrderItemAssignment
from market.helpers.pricing import get_history_averages_by_type_id
from market.models import (
    EveMarketContract,
    EveMarketContractItem,
    EveMarketInferredSale,
)

WINDOW_DAYS = 90
MONTHS = WINDOW_DAYS / 30
TOP_USED_IN = 8
TOP_SOURCES = 5
SOURCE_VOLUME_M3 = 1000


class Moves:
    """Units and ISK per product and way, in the window and by week."""

    def __init__(self, tabs: dict[int, str], prices: dict, weeks, since):
        self.tabs = tabs
        self.prices = prices
        self.weeks = weeks
        self.since = since
        # The first week can start before or after the 90 days do.
        self.first: datetime = min(since, weeks.first)
        self._totals = defaultdict(lambda: [0, 0.0])
        self._weekly = defaultdict(float)

    def type_ids(self, *tabs: str) -> list[int]:
        return [tid for tid, tab in self.tabs.items() if tab in tabs]

    def guide(self, type_id: int) -> float:
        return float(self.prices.get(type_id) or 0)

    def add(self, type_id, way, units, isk, moment) -> None:
        if way not in WAYS[self.tabs[type_id]]:
            return
        if moment >= self.since:
            total = self._totals[type_id, way]
            total[0] += units
            total[1] += isk
        week = self.weeks.index(moment)
        if week is not None:
            self._weekly[type_id, way, week] += isk

    def summary(self, type_id: int) -> dict:
        """A month's average over the window, for the page and the list."""
        ways = []
        for way in WAYS[self.tabs[type_id]]:
            units, isk = self._totals.get((type_id, way), (0, 0.0))
            ways.append(
                {"way": way, "units": units / MONTHS, "isk": isk / MONTHS}
            )
        return {
            "isk": sum(way["isk"] for way in ways),
            "units": sum(way["units"] for way in ways),
            "ways": ways,
        }

    def weekly(self, type_id: int) -> list[dict]:
        return [
            {
                "week_start": start,
                "isk": [
                    self._weekly.get((type_id, way, i), 0.0)
                    for way in WAYS[self.tabs[type_id]]
                ],
            }
            for i, start in enumerate(self.weeks.starts)
        ]


def add_market_sales(moves: Moves) -> None:
    for tid, units, price, moment in EveMarketInferredSale.objects.filter(
        item_id__in=moves.type_ids(*WAYS), inferred_at__gte=moves.first
    ).values_list("item_id", "quantity", "price", "inferred_at"):
        moves.add(tid, MARKET, units, units * float(price), moment)


def hull_type_ids():
    """Every ship, as a subquery."""
    return EveType.objects.filter(
        eve_group__eve_category_id=CATEGORY_SHIP
    ).values("id")


def _units_by_contract(items) -> dict[int, dict[int, int]]:
    found = defaultdict(dict)
    for contract_id, type_id, units in (
        items.order_by()
        .values("contract_id", "type_id")
        .annotate(units=Sum("quantity"))
        .values_list("contract_id", "type_id", "units")
    ):
        found[contract_id][type_id] = units
    return found


def _price_shares(units_by_type, price, guides) -> dict[int, float]:
    """The contract's price split by what each type in it is worth, or
    evenly by unit when one of them has no market price."""
    worth = {
        tid: units * float(guides.get(tid) or 0)
        for tid, units in units_by_type.items()
    }
    if not all(worth.values()):
        worth = dict(units_by_type)
    total = sum(worth.values())
    return {tid: price * value / total for tid, value in worth.items()}


def add_contracts(moves: Moves) -> None:
    finished = EveMarketContract.objects.filter(
        status="finished",
        completed_at__gte=moves.first,
        # A gift or a move between pilots, not a sale.
        price__gt=0,
    )
    items = EveMarketContractItem.objects.filter(
        is_included=True, quantity__gt=0, contract__in=finished
    )
    hulls = _units_by_contract(items.filter(type_id__in=hull_type_ids()))
    # Items are only read while a contract is open, so a quick sale has none:
    # what we know is the fit its title was matched to.
    for contract_id, hull in finished.filter(
        items_fetched=False, fitting__isnull=False
    ).values_list("id", "fitting__ship_id"):
        hulls.setdefault(contract_id, {hull: 1})
    # What is fitted to or packed in a ship goes with the ship.
    loose_ids = set(
        items.filter(type_id__in=moves.type_ids(COMPONENTS)).values_list(
            "contract_id", flat=True
        )
    ) - set(hulls)
    loose = _units_by_contract(items.filter(contract_id__in=loose_ids))
    ships = set(moves.type_ids(SHIPS))
    sold = {cid: units for cid, units in hulls.items() if ships & set(units)}
    sold.update(loose)

    contracts = list(
        EveMarketContract.objects.filter(pk__in=sold).values(
            "id",
            "title",
            "price",
            "issued_at",
            "completed_at",
            "issuer_external_id",
            "assignee_id",
            "acceptor_id",
        )
    )
    handovers = handover_contract_ids(
        [
            FinishedContract(
                contract_id=row["id"],
                title=row["title"],
                issued_at=row["issued_at"],
                completed_at=row["completed_at"],
                issuer_id=row["issuer_external_id"],
                recipient_ids=frozenset(
                    i for i in (row["assignee_id"], row["acceptor_id"]) if i
                ),
                units=hulls[row["id"]],
            )
            for row in contracts
            if row["id"] in hulls
        ]
    )
    guides = get_history_averages_by_type_id(
        list({tid for units in sold.values() for tid in units})
    )
    for row in contracts:
        if row["id"] in handovers:
            continue
        units_by_type = sold[row["id"]]
        shares = _price_shares(units_by_type, float(row["price"]), guides)
        for tid, isk in shares.items():
            if tid in moves.tabs:
                moves.add(
                    tid,
                    CONTRACTS,
                    units_by_type[tid],
                    isk,
                    row["completed_at"],
                )


def add_orders(moves: Moves) -> None:
    for (
        tid,
        units,
        agreed,
        listed,
        moment,
    ) in IndustryOrderItemAssignment.objects.filter(
        order_item__eve_type_id__in=moves.type_ids(SHIPS),
        delivered_at__gte=moves.first,
        delivered_quantity__gt=0,
    ).values_list(
        "order_item__eve_type_id",
        "delivered_quantity",
        "target_unit_price",
        "order_item__target_unit_price",
        "delivered_at",
    ):
        price = float(agreed or listed or 0) or moves.guide(tid)
        moves.add(tid, ORDERS, units, units * price, moment)


def add_builds(moves: Moves, jobs) -> dict[int, list[dict]]:
    """Count what finished jobs used; returns type id -> what used it.

    ``jobs`` are (blueprint, activity, runs, end) of finished jobs.
    """
    inputs = defaultdict(list)
    for (
        blueprint,
        activity,
        tid,
        units,
    ) in EveIndustryActivityMaterial.objects.filter(
        material_eve_type_id__in=moves.type_ids(COMPONENTS, MATERIALS),
        eve_type_id__in={job[0] for job in jobs},
    ).values_list(
        "eve_type_id", "activity_id", "material_eve_type_id", "quantity"
    ):
        inputs[blueprint, activity].append((tid, units))

    used = defaultdict(Counter)  # type id -> (blueprint, activity) -> units
    for blueprint, activity, runs, moment in jobs:
        for tid, per_run in inputs.get((blueprint, activity), ()):
            units = runs * per_run
            moves.add(tid, BUILDS, units, units * moves.guide(tid), moment)
            if moment >= moves.since:
                used[tid][blueprint, activity] += units

    top = {
        tid: recipes.most_common(TOP_USED_IN) for tid, recipes in used.items()
    }
    recipes = {recipe for rows in top.values() for recipe, _ in rows}
    products = {
        (blueprint, activity): (tid, name)
        for blueprint, activity, tid, name in (
            EveIndustryActivityProduct.objects.filter(
                eve_type_id__in={blueprint for blueprint, _ in recipes}
            ).values_list(
                "eve_type_id",
                "activity_id",
                "product_eve_type_id",
                "product_eve_type__name",
            )
        )
    }
    return {
        tid: [
            {
                "type_id": products[recipe][0],
                "name": products[recipe][1],
                "units": units / MONTHS,
            }
            for recipe, units in rows
            if recipe in products
        ]
        for tid, rows in top.items()
    }


def add_buyback(moves: Moves) -> None:
    materials = set(moves.type_ids(MATERIALS))
    id_by_name = dict(
        EveType.objects.filter(id__in=materials).values_list("name", "id")
    )
    rate = EveBuybackSettings.load().ore_refine
    rows = (
        BuybackLedgerEntry.objects.accepted()
        .filter(
            reason=BuybackLedgerEntry.Reason.IN_CONTRACT,
            occurred_at__gte=moves.first,
        )
        .values_list(
            "eve_type_id",
            "eve_type__name",
            "eve_type__eve_group_id",
            "eve_type__eve_group__eve_category_id",
            "quantity",
            "occurred_at",
        )
    )
    yields = {}
    # Yields we don't store are left out rather than asked of ESI.
    with stored_data():
        for tid, name, group_id, category_id, units, moment in rows:
            if tid in materials:
                parts = {name: 1}
            elif category_id == CATEGORY_ASTEROID:
                if tid not in yields:
                    refine = (
                        ice_reprocessing_yields
                        if group_id == GROUP_ICE
                        else ore_reprocessing_yields
                    )
                    yields[tid] = refine(name, refine_rate=rate)
                parts = yields[tid]
            else:
                continue
            for material, per_unit in parts.items():
                mid = tid if tid in materials else id_by_name.get(material)
                if mid is not None:
                    got = units * per_unit
                    moves.add(
                        mid, BUYBACK, got, got * moves.guide(mid), moment
                    )


def ore_sources(type_ids) -> dict[int, list[dict]]:
    """type id -> the ores and ices with the most of it per 1,000 m³."""
    found = defaultdict(list)
    for tid, amount, ore_id, name, portion, volume in (
        EveTypeMaterial.objects.filter(
            material_eve_type_id__in=type_ids,
            eve_type__published=True,
            eve_type__eve_group__eve_category_id=CATEGORY_ASTEROID,
            eve_type__volume__gt=0,
        )
        .exclude(eve_type__name__startswith="Compressed ")
        .values_list(
            "material_eve_type_id",
            "quantity",
            "eve_type_id",
            "eve_type__name",
            "eve_type__portion_size",
            "eve_type__volume",
        )
    ):
        # Richer grades of the same ore would fill the list.
        if split_ore_variant(name)[1] != 1:
            continue
        found[tid].append(
            {
                "type_id": ore_id,
                "name": name,
                "units": round(
                    amount / (portion or 1) / volume * SOURCE_VOLUME_M3
                ),
            }
        )
    return {
        tid: sorted(
            (row for row in rows if row["units"]),
            key=lambda row: (-row["units"], row["name"]),
        )[:TOP_SOURCES]
        for tid, rows in found.items()
    }


def window_start(now: datetime) -> datetime:
    return now - timedelta(days=WINDOW_DAYS)
