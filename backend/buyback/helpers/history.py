"""Buyback history: what was sold to buyback and bought from it, in one list.

Sells are contracts to M-EXC. Buys are pending purchase orders, contracts
from M-EXC, and the market orders buyback once sold through. A finished
purchase order isn't a row of its own: the contract that delivered it is.

Members see every trade; anyone else sees only their own characters' trades.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db.models import Max, QuerySet
from django.utils import timezone

from buyback.helpers.auth import can_manage_stock_sales
from buyback.helpers.contracts_ledger import mexc_item_exchange_contracts
from buyback.helpers.purchase_orders import pending_order_entity_ids
from buyback.models import (
    BUYBACK_CORP_FALLBACK_NAME,
    BUYBACK_CORPORATION_ID,
    BuybackContract,
    BuybackLedgerEntry,
    BuybackPurchaseOrder,
    EveBuybackSettings,
)
from eveonline.helpers.characters import user_characters
from eveonline.helpers.characters.identity import primary_characters_for_users
from eveonline.helpers.corporation_contract_display import (
    acceptor_display,
    corp_display_name,
    display_character,
    resolve_characters,
    resolve_location_names,
)
from eveonline.models import EveCorporation
from groups.helpers.feature_access import is_community_member

SELL = "sell"
BUY = "buy"
KINDS = (SELL, BUY)

SOURCE_CONTRACT = "contract"
SOURCE_ORDER = "order"
SOURCE_MARKET = "market"

WINDOW_DAYS = 30


@dataclass
class HistoryRow:
    kind: str
    source: str
    id: int
    status: str
    created_at: datetime
    pilot_id: int | None
    location_id: int | None
    volume: int
    price: int
    accepted_by_id: int | None = None
    order: BuybackPurchaseOrder | None = None
    pilot_name: str = ""
    pilot_is_corporation: bool = False
    location_name: str = ""
    accepted_by_name: str = ""


@dataclass
class HistoryStats:
    outstanding_count: int
    finished_count: int
    average_processing_seconds: int | None
    updated_at: datetime | None
    window_days: int = WINDOW_DAYS


@dataclass
class History:
    outstanding: list[HistoryRow]
    finished: list[HistoryRow]
    finished_total: int
    stats: HistoryStats
    can_manage: bool = False
    # The viewer sees only their own trades, not everyone's.
    own_only: bool = False
    # The finished or cancelled order a link asked for, if the viewer may see it.
    linked_order: HistoryRow | None = None
    linked_order_missing: bool = False


def _bought_contracts():
    """Contracts from M-EXC to whoever bought the stock."""
    return mexc_item_exchange_contracts().exclude(
        assignee_id=BUYBACK_CORPORATION_ID
    )


def _market_sales():
    return BuybackLedgerEntry.objects.filter(
        reason=BuybackLedgerEntry.Reason.SOLD_ORDER
    )


def _contract_row(contract, kind: str) -> HistoryRow:
    sell = kind == SELL
    return HistoryRow(
        kind=kind,
        source=SOURCE_CONTRACT,
        id=contract.contract_id,
        status=contract.status,
        created_at=contract.date_issued,
        pilot_id=contract.issuer_id if sell else contract.assignee_id,
        location_id=contract.start_location_id or contract.end_location_id,
        volume=int(contract.volume or 0),
        price=int(contract.price or 0),
        # Whoever at buyback dealt with it: they accept what is sold to
        # them, and put up the contract for what is bought.
        accepted_by_id=contract.acceptor_id if sell else contract.issuer_id,
    )


def _market_row(entry: BuybackLedgerEntry) -> HistoryRow:
    return HistoryRow(
        kind=BUY,
        source=SOURCE_MARKET,
        id=entry.pk,
        status="finished",
        created_at=entry.occurred_at,
        pilot_id=entry.counterparty_id,
        location_id=entry.location_id,
        volume=round((entry.eve_type.volume or 0) * entry.quantity),
        price=int(entry.isk_total or 0),
        pilot_name=entry.counterparty_name,
    )


def _order_row(
    order: BuybackPurchaseOrder, location_id: int | None
) -> HistoryRow:
    return HistoryRow(
        kind=BUY,
        source=SOURCE_ORDER,
        id=order.pk,
        status=order.status,
        created_at=order.created_at,
        pilot_id=order.character_id,
        location_id=location_id,
        volume=round(
            sum(
                (line.eve_type.volume or 0) * line.quantity
                for line in order.lines.all()
            )
        ),
        price=int(order.contract_total),
        order=order,
        pilot_name=order.character_name,
    )


def _visible_orders(user, can_manage: bool):
    """A pilot sees their own purchases; the buyback team sees them all."""
    orders = BuybackPurchaseOrder.objects.select_related(
        "completed_by"
    ).prefetch_related("lines__eve_type")
    if can_manage:
        return orders
    if not getattr(user, "is_authenticated", False):
        return orders.none()
    return orders.filter(created_by=user)


def sees_every_trade(user) -> bool:
    """Who traded with buyback, and for how much, is for members."""
    return can_manage_stock_sales(user) or is_community_member(user)


def _own_character_ids(user) -> set[int]:
    if not getattr(user, "is_authenticated", False):
        return set()
    return {character.character_id for character in user_characters(user)}


def _traded_by(queryset: QuerySet, field: str, own: set[int] | None):
    """Only the rows of these characters; every row when ``own`` is None."""
    return (
        queryset if own is None else queryset.filter(**{f"{field}__in": own})
    )


def _pick_up_location_id() -> int | None:
    location = EveBuybackSettings.load().location
    return location.location_id if location else None


def _outstanding_rows(orders, location_id: int | None) -> list[HistoryRow]:
    rows = [
        _contract_row(contract, SELL)
        for contract in BuybackContract.objects.active()
    ]
    rows += [
        _order_row(order, location_id)
        for order in orders.filter(status=BuybackPurchaseOrder.Status.PENDING)
    ]
    # An order whose contract is already up shows once, as the order.
    ordered = pending_order_entity_ids()
    rows += [
        _contract_row(contract, BUY)
        for contract in _bought_contracts().filter(
            status__in=["outstanding", "in_progress"]
        )
        if contract.assignee_id not in ordered
    ]
    return _newest_first(rows)


def _newest_first(rows: list[HistoryRow]) -> list[HistoryRow]:
    return sorted(rows, key=lambda row: (row.created_at, row.id), reverse=True)


def _finished_page(
    kinds, limit: int, offset: int, own: set[int] | None
) -> tuple[list[HistoryRow], int]:
    """One page across the three tables, newest first.

    Only ids and dates are read for the whole list; the page's rows are
    then loaded by id. ``own`` keeps only the trades of those characters.
    """
    sources = {}
    if SELL in kinds:
        sources[SELL] = (
            _traded_by(BuybackContract.objects.finished(), "issuer_id", own),
            "date_issued",
        )
    if BUY in kinds:
        sources[BUY] = (
            _traded_by(
                _bought_contracts().filter(status="finished"),
                "assignee_id",
                own,
            ),
            "date_issued",
        )
        sources[SOURCE_MARKET] = (
            _traded_by(_market_sales(), "counterparty_id", own),
            "occurred_at",
        )

    keys = [
        (created_at, pk, name)
        for name, (queryset, date_field) in sources.items()
        for pk, created_at in queryset.order_by().values_list("pk", date_field)
        if created_at is not None
    ]
    keys.sort(reverse=True)
    page = keys[offset : offset + limit]

    found = {}
    for name, (queryset, _) in sources.items():
        if name == SOURCE_MARKET:
            queryset = queryset.select_related("eve_type")
        pks = [pk for _, pk, source in page if source == name]
        for pk, item in queryset.in_bulk(pks).items():
            found[(name, pk)] = (
                _market_row(item)
                if name == SOURCE_MARKET
                else _contract_row(item, name)
            )
    rows = [found[(name, pk)] for _, pk, name in page if (name, pk) in found]
    return rows, len(keys)


def _average_processing_seconds(since) -> int | None:
    durations = [
        (completed - issued).total_seconds()
        for issued, completed in BuybackContract.objects.finished()
        .filter(date_completed__gte=since, date_issued__isnull=False)
        .values_list("date_issued", "date_completed")
    ]
    if not durations:
        return None
    return int(round(sum(durations) / len(durations)))


def _stats(outstanding_count: int) -> HistoryStats:
    since = timezone.now() - timedelta(days=WINDOW_DAYS)
    finished_contracts = mexc_item_exchange_contracts().filter(
        status="finished", date_completed__gte=since
    )
    return HistoryStats(
        outstanding_count=outstanding_count,
        finished_count=finished_contracts.count()
        + _market_sales().filter(occurred_at__gte=since).count(),
        average_processing_seconds=_average_processing_seconds(since),
        updated_at=mexc_item_exchange_contracts().aggregate(
            latest=Max("updated_at")
        )["latest"],
    )


def _corporation_names(rows: list[HistoryRow], characters) -> dict[int, str]:
    ids = {
        row.pilot_id
        for row in rows
        if row.pilot_id and row.pilot_id not in characters
    }
    return dict(
        EveCorporation.objects.filter(corporation_id__in=ids).values_list(
            "corporation_id", "name"
        )
    )


def _ledger_names(rows: list[HistoryRow], known) -> dict[int, tuple[str, str]]:
    """Names the contract sync stored for buyers who aren't on the site."""
    ids = {
        row.pilot_id
        for row in rows
        if row.pilot_id and row.pilot_id not in known and not row.pilot_name
    }
    if not ids:
        return {}
    return {
        entity_id: (name, kind)
        for entity_id, name, kind in BuybackLedgerEntry.objects.filter(
            counterparty_id__in=ids
        )
        .exclude(counterparty_name="")
        .order_by()
        .values_list(
            "counterparty_id", "counterparty_name", "counterparty_kind"
        )
        .distinct()
    }


def _fill_names(rows: list[HistoryRow]) -> None:
    """Pilots by their main, places by their short name, for every row."""
    characters = resolve_characters(
        {row.pilot_id for row in rows if row.pilot_id}
        | {row.accepted_by_id for row in rows if row.accepted_by_id}
    )
    corporations = _corporation_names(rows, characters)
    ledger = _ledger_names(rows, characters.keys() | corporations.keys())
    places = resolve_location_names(
        {int(row.location_id) for row in rows if row.location_id}
    )
    closers = primary_characters_for_users(
        {
            row.order.completed_by_id
            for row in rows
            if row.order and row.order.completed_by_id
        }
    )

    for row in rows:
        row.location_name = places.get(row.location_id, "")
        pilot = display_character(characters.get(row.pilot_id))
        if pilot:
            row.pilot_id = pilot.character_id
            row.pilot_name = pilot.character_name or ""
        elif row.pilot_id in corporations:
            row.pilot_name = corporations[row.pilot_id] or ""
            row.pilot_is_corporation = True
        elif row.pilot_id in ledger:
            row.pilot_name, kind = ledger[row.pilot_id]
            row.pilot_is_corporation = kind == "corporation"

        if row.order and row.order.completed_by_id:
            closer = closers.get(row.order.completed_by_id)
        else:
            closer = acceptor_display(characters.get(row.accepted_by_id))
        if closer:
            row.accepted_by_id = closer.character_id
            row.accepted_by_name = closer.character_name or ""
        elif row.accepted_by_id == BUYBACK_CORPORATION_ID:
            row.accepted_by_id = None
            row.accepted_by_name = corp_display_name(
                BUYBACK_CORPORATION_ID, BUYBACK_CORP_FALLBACK_NAME
            )


def buyback_history(
    user,
    *,
    kind: str = "",
    limit: int,
    offset: int,
    order_id: int | None = None,
) -> History:
    """Outstanding sales and purchases, and one page of the finished ones."""
    kinds = (kind,) if kind in KINDS else KINDS
    can_manage = can_manage_stock_sales(user)
    orders = _visible_orders(user, can_manage)
    location_id = _pick_up_location_id()
    own = None if sees_every_trade(user) else _own_character_ids(user)

    all_outstanding = _outstanding_rows(orders, location_id)
    outstanding = [
        row
        for row in all_outstanding
        if row.kind in kinds
        # `orders` already holds only the purchases this viewer may see.
        and (own is None or row.order or row.pilot_id in own)
    ]
    finished, finished_total = _finished_page(kinds, limit, offset, own)

    linked, missing = None, False
    if order_id is not None:
        order = orders.filter(pk=order_id).first()
        missing = order is None
        # A pending one is already in Outstanding.
        if order and order.status != BuybackPurchaseOrder.Status.PENDING:
            linked = _order_row(order, location_id)

    _fill_names([*outstanding, *finished, *([linked] if linked else [])])
    return History(
        outstanding=outstanding,
        finished=finished,
        finished_total=finished_total,
        stats=_stats(len(all_outstanding)),
        can_manage=can_manage,
        own_only=own is not None,
        linked_order=linked,
        linked_order_missing=missing,
    )
