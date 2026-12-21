"""Sync a character's wallet (balance, journal, transactions) and market
orders (open and history) from ESI.

Run by the ``wallet`` and ``orders`` character sync sections. Each ESI read
that fails is skipped and logged; the section's outcome comes from the
response codes (``eveonline.character_sync.classify``), so a failed read is
retried on the usual schedule and the stored rows are kept.
"""

from __future__ import annotations

import logging
from decimal import Decimal

from django.db import connection
from django.db.models import Q
from django.utils import timezone

from eveonline.client import EsiClient
from eveonline.helpers.esi import parse_esi_date
from eveonline.models import (
    EveCharacter,
    EveCharacterMarketOrder,
    EveCharacterWallet,
    EveCharacterWalletJournalEntry,
    EveCharacterWalletTransaction,
)

logger = logging.getLogger(__name__)

BULK_BATCH = 1000

ORDER_UPDATE_FIELDS = [
    "type_id",
    "region_id",
    "location_id",
    "range",
    "is_buy_order",
    "is_corporation",
    "price",
    "volume_total",
    "volume_remain",
    "min_volume",
    "escrow",
    "issued",
    "duration",
    "state",
    "updated_at",
]


def _decimal(value) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _character(character_id: int) -> EveCharacter | None:
    character = EveCharacter.objects.filter(character_id=character_id).first()
    if character is None or character.esi_suspended:
        return None
    return character


def _insert_new(model, character, key: str, rows: list) -> int:
    """Insert rows whose ``key`` the character doesn't have yet. Journal and
    transaction rows never change once written, so known ones are skipped."""
    if not rows:
        return 0
    # ESI ids only grow, so a range on the unique index reads just the
    # stored rows ESI still returns, instead of one IN list per page.
    oldest = min(getattr(row, key) for row in rows)
    known = set(
        model.objects.filter(
            character=character, **{f"{key}__gte": oldest}
        ).values_list(key, flat=True)
    )
    # One row per key: a paged read can repeat a row across pages.
    new = list(
        {
            getattr(row, key): row
            for row in rows
            if getattr(row, key) not in known
        }.values()
    )
    # No ignore_conflicts: on MySQL it is INSERT IGNORE, which also hides
    # truncated values. The character sync lock keeps two syncs of one
    # character apart, so a duplicate key here is a real error.
    model.objects.bulk_create(new, batch_size=BULK_BATCH)
    return len(new)


def _journal_entry(character, raw: dict):
    if raw.get("id") is None or not raw.get("date"):
        return None
    return EveCharacterWalletJournalEntry(
        character=character,
        ref_id=int(raw["id"]),
        date=parse_esi_date(raw["date"]),
        ref_type=raw.get("ref_type") or "",
        amount=_decimal(raw.get("amount")),
        balance=_decimal(raw.get("balance")),
        description=raw.get("description") or "",
        reason=raw.get("reason") or "",
        first_party_id=raw.get("first_party_id"),
        second_party_id=raw.get("second_party_id"),
        context_id=raw.get("context_id"),
        context_id_type=raw.get("context_id_type") or "",
        tax=_decimal(raw.get("tax")),
        tax_receiver_id=raw.get("tax_receiver_id"),
    )


def _transaction(character, raw: dict):
    required = (
        "transaction_id",
        "date",
        "type_id",
        "quantity",
        "unit_price",
        "client_id",
        "location_id",
        "journal_ref_id",
    )
    if any(raw.get(name) is None for name in required):
        return None
    return EveCharacterWalletTransaction(
        character=character,
        transaction_id=int(raw["transaction_id"]),
        date=parse_esi_date(raw["date"]),
        type_id=int(raw["type_id"]),
        quantity=int(raw["quantity"]),
        unit_price=_decimal(raw["unit_price"]),
        client_id=int(raw["client_id"]),
        location_id=int(raw["location_id"]),
        is_buy=bool(raw.get("is_buy")),
        is_personal=bool(raw.get("is_personal")),
        journal_ref_id=int(raw["journal_ref_id"]),
    )


def _not_read(part: str, character_id: int, response) -> None:
    logger.debug(
        "Wallet %s for %s not read: %s",
        part,
        character_id,
        response.response_code,
    )


def update_character_wallet(character_id: int) -> dict:
    """Store the balance and any new journal and transaction rows.

    Returns what was written, by part. The first read ESI refuses ends the
    run (docs/architecture/external-limits.md: stop at the first failed
    call), so the parts after it are absent.
    """
    character = _character(character_id)
    if character is None:
        return {}
    client = EsiClient(character)
    written: dict = {}

    response = client.get_character_wallet_balance()
    if not response.success() or response.data is None:
        _not_read("balance", character_id, response)
        return written
    EveCharacterWallet.objects.update_or_create(
        character=character,
        defaults={
            "balance": _decimal(response.data),
            "synced_at": timezone.now(),
        },
    )
    written["balance"] = 1

    response = client.get_character_wallet_journal()
    if not response.success():
        _not_read("journal", character_id, response)
        return written
    rows = [_journal_entry(character, raw) for raw in response.data or []]
    written["journal"] = _insert_new(
        EveCharacterWalletJournalEntry,
        character,
        "ref_id",
        [row for row in rows if row],
    )

    response = client.get_character_wallet_transactions()
    if not response.success():
        _not_read("transactions", character_id, response)
        return written
    rows = [_transaction(character, raw) for raw in response.data or []]
    written["transactions"] = _insert_new(
        EveCharacterWalletTransaction,
        character,
        "transaction_id",
        [row for row in rows if row],
    )
    return written


def _order(character, raw: dict, state: str):
    required = (
        "order_id",
        "type_id",
        "region_id",
        "location_id",
        "price",
        "volume_total",
        "volume_remain",
        "issued",
        "duration",
    )
    if any(raw.get(name) is None for name in required):
        return None
    return EveCharacterMarketOrder(
        character=character,
        order_id=int(raw["order_id"]),
        type_id=int(raw["type_id"]),
        region_id=int(raw["region_id"]),
        location_id=int(raw["location_id"]),
        range=raw.get("range") or "",
        is_buy_order=bool(raw.get("is_buy_order")),
        is_corporation=bool(raw.get("is_corporation")),
        price=_decimal(raw["price"]),
        volume_total=int(raw["volume_total"]),
        volume_remain=int(raw["volume_remain"]),
        min_volume=raw.get("min_volume"),
        escrow=_decimal(raw.get("escrow")),
        issued=parse_esi_date(raw["issued"]),
        duration=int(raw["duration"]),
        state=raw.get("state") or state,
        updated_at=timezone.now(),
    )


def update_character_orders(character_id: int) -> dict:
    """Upsert the character's open orders and order history.

    An order that was open, isn't any more, and isn't in history yet is
    marked closed; history gives its final state on a later sync.
    """
    character = _character(character_id)
    if character is None:
        return {}
    client = EsiClient(character)

    open_response = client.get_character_orders()
    if not open_response.success():
        logger.debug(
            "Open orders for %s not read: %s",
            character_id,
            open_response.response_code,
        )
        return {}
    history_response = client.get_character_order_history()

    orders: dict[int, EveCharacterMarketOrder] = {}
    if history_response.success():
        for raw in history_response.results() or []:
            order = _order(
                character, raw, EveCharacterMarketOrder.STATE_EXPIRED
            )
            if order:
                orders[order.order_id] = order
    else:
        logger.debug(
            "Order history for %s not read: %s",
            character_id,
            history_response.response_code,
        )
    open_ids = set()
    for raw in open_response.results() or []:
        order = _order(character, raw, EveCharacterMarketOrder.STATE_OPEN)
        if order:
            order.state = EveCharacterMarketOrder.STATE_OPEN
            orders[order.order_id] = order
            open_ids.add(order.order_id)

    # History rows are final: skip the ones already stored as they are.
    # Only the rows this run can change: stored open orders, and the
    # orders ESI just returned. Orders are kept forever, so the rest grows.
    stored = {
        order_id: (state, volume_remain)
        for order_id, state, volume_remain in EveCharacterMarketOrder.objects.filter(
            Q(state=EveCharacterMarketOrder.STATE_OPEN)
            | Q(order_id__in=list(orders)),
            character=character,
        ).values_list(
            "order_id", "state", "volume_remain"
        )
    }
    changed = [
        order
        for order in orders.values()
        if order.order_id in open_ids
        or stored.get(order.order_id) != (order.state, order.volume_remain)
    ]
    EveCharacterMarketOrder.objects.bulk_create(
        changed,
        batch_size=BULK_BATCH,
        update_conflicts=True,
        # MySQL upserts on any unique key and refuses a target; SQLite and
        # Postgres need one.
        unique_fields=(
            ["character", "order_id"]
            if connection.features.supports_update_conflicts_with_target
            else None
        ),
        update_fields=ORDER_UPDATE_FIELDS,
    )
    gone = [
        order_id
        for order_id, (state, _) in stored.items()
        if state == EveCharacterMarketOrder.STATE_OPEN
        and order_id not in orders
    ]
    closed = EveCharacterMarketOrder.objects.filter(
        character=character, order_id__in=gone
    ).update(
        state=EveCharacterMarketOrder.STATE_CLOSED,
        updated_at=timezone.now(),
    )
    return {
        "open": len(open_ids),
        "history": len(changed) - len(open_ids),
        "closed": closed,
    }
