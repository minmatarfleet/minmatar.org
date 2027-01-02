"""Buyback stockpile overview metrics."""

from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from eveuniverse.models import EveType

from app.cache import CachedRollup
from buyback.helpers.remaining import (
    available_stock_quantities,
    hangar_snapshot_quantities,
    pending_purchase_quantities,
)
from buyback.helpers.valuation import batch_estimate_guide_isk
from buyback.models import BUYBACK_CORPORATION_ID, BuybackLedgerEntry
from eveonline.client import EsiClient
from eveonline.helpers.corporations import (
    SCOPE_CORPORATION_WALLET,
    get_director_with_scope,
)
from eveonline.models import EveCorporation

logger = logging.getLogger(__name__)

TURNOVER_WINDOW_DAYS = 30
SALE_REASONS = (
    BuybackLedgerEntry.Reason.SOLD_ORDER,
    BuybackLedgerEntry.Reason.SOLD_CONTRACT,
)

# The wallet balance is a live ESI read and the turnover prices a month of
# sales; both change slowly. The stock values stay live, so they always match
# the stock listed beside them. The wallet is kept apart: a failed read is
# None, which isn't kept, so the next request asks again.
SLOW_STATS_TTL = 5 * 60
WALLET_BALANCE = CachedRollup(
    key="buyback:wallet_balance:v1",
    ttl=SLOW_STATS_TTL,
    lock_key="buyback:wallet_balance:computing",
    lock_ttl=60,
)
TURNOVER_VALUE = CachedRollup(
    key="buyback:turnover_value:v1",
    ttl=SLOW_STATS_TTL,
    lock_key="buyback:turnover_value:computing",
    lock_ttl=60,
)


def _guide_value(quantities: dict[int, int]) -> int:
    type_ids = [type_id for type_id, qty in quantities.items() if qty > 0]
    names = {
        eve_type.id: eve_type.name
        for eve_type in EveType.objects.filter(id__in=type_ids)
    }
    rows = [
        (type_id, names[type_id], quantities[type_id])
        for type_id in type_ids
        if names.get(type_id)
    ]
    totals = batch_estimate_guide_isk(rows)
    return int(round(sum(value for value in totals if value is not None)))


def compute_stockpile_value() -> int:
    """
    Jita guide value of the stock the page lists for sale.

    Same pool as GET /stock: hangar snapshot minus sales since the scan
    minus pending purchase reservations.
    """
    return _guide_value(available_stock_quantities())


def compute_reserved_value() -> int:
    """Value of hangar stock held for pending purchase orders."""
    hangar = hangar_snapshot_quantities()
    pending = pending_purchase_quantities()
    if hangar is not None:
        pending = {
            type_id: min(qty, max(hangar.get(type_id, 0), 0))
            for type_id, qty in pending.items()
        }
    return _guide_value(pending)


def fetch_corporation_wallet_balance() -> int | None:
    """Sum of M-EXC wallet division balances, or None if ESI unavailable."""
    try:
        corp = EveCorporation.objects.get(
            corporation_id=BUYBACK_CORPORATION_ID
        )
    except EveCorporation.DoesNotExist:
        logger.warning("M-EXC corporation %s missing", BUYBACK_CORPORATION_ID)
        return None
    character = get_director_with_scope(corp, SCOPE_CORPORATION_WALLET)
    if character is None:
        logger.warning("No director with corp wallet scope for M-EXC")
        return None
    response = EsiClient(character).get_corporation_wallets(
        BUYBACK_CORPORATION_ID
    )
    if not response.success():
        logger.warning("Corp wallets ESI failed: %s", response.response_code)
        return None
    total = Decimal("0")
    for row in response.results() or []:
        balance = row.get("balance")
        if balance is None:
            continue
        total += Decimal(str(balance))
    return int(total)


def compute_turnover_value(*, window_days: int = TURNOVER_WINDOW_DAYS) -> int:
    """ISK out via sold_order / sold_contract over the window."""
    since = timezone.now() - timedelta(days=window_days)
    entries = list(
        BuybackLedgerEntry.objects.accepted()
        .filter(
            reason__in=SALE_REASONS,
            occurred_at__gte=since,
        )
        .select_related("eve_type")
    )
    recorded = Decimal("0")
    missing_rows: list[tuple[int, str, int]] = []
    for entry in entries:
        if entry.isk_total is not None:
            recorded += Decimal(entry.isk_total)
            continue
        missing_rows.append(
            (entry.eve_type_id, entry.eve_type.name, int(entry.quantity))
        )
    estimates = batch_estimate_guide_isk(missing_rows)
    estimated = sum(
        (Decimal(str(value)) for value in estimates if value is not None),
        Decimal("0"),
    )
    return int(round(recorded + estimated))


def compute_stock_stats() -> dict:
    return {
        "stockpile_value": compute_stockpile_value(),
        "reserved_value": compute_reserved_value(),
        "remaining_isk": WALLET_BALANCE.get_or_compute(
            fetch_corporation_wallet_balance,
            # A failed read stores nothing: don't wait long for one.
            wait_seconds=1,
        ),
        "turnover_value": TURNOVER_VALUE.get_or_compute(
            compute_turnover_value
        ),
        "window_days": TURNOVER_WINDOW_DAYS,
    }
