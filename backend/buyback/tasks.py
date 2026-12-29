"""Celery tasks for buyback ledger and weekly metrics."""

from __future__ import annotations

import logging

from celery import shared_task

from buyback.discord_tasks import (  # noqa: F401  # pylint: disable=unused-import
    notify_buyback_purchase_created_task,
    notify_buyback_purchase_status_changed_task,
)
from buyback.helpers.refresh import refresh_buyback_ledger

logger = logging.getLogger(__name__)


@shared_task
def sweep_buyback_purchase_orders_task() -> dict:
    """Hourly: mirror threads, remind stalled sales, auto-cancel."""
    # pylint: disable=import-outside-toplevel
    from buyback.helpers.purchase_sweep import sweep_buyback_purchase_orders

    return sweep_buyback_purchase_orders()


@shared_task
def sync_buyback_ledger_task():
    """Hourly-ish: contracts in/out, sell fills, hangar snapshot → Unknown."""
    result = refresh_buyback_ledger(
        sync_contracts=True,
        sync_sell_orders=True,
        snapshot_hangar=True,
        refresh_metrics=False,
        seed_allowlist=False,
    )
    logger.info("sync_buyback_ledger_task done: %s", result)
    return result


@shared_task(expires=10 * 60, exclusive=10 * 60)
def sync_buyback_contracts_task() -> dict:
    """Every 10 minutes: M-EXC's corporation contracts and the contract
    ledger, then a Discord flag on open contracts that hold items whose
    price jumped. The hourly task still takes the hangar snapshot (ESI caches
    corporation assets for an hour) and syncs sell fills.
    """
    # pylint: disable=import-outside-toplevel
    from buyback.helpers.contract_flags import sync_contract_flags
    from buyback.models import BUYBACK_CORPORATION_ID
    from eveonline.helpers.corporations import update_corporation_contracts
    from eveonline.utils import get_esi_downtime_countdown

    if get_esi_downtime_countdown() > 0:
        return {"skipped": "downtime"}
    synced = update_corporation_contracts(BUYBACK_CORPORATION_ID)
    result = refresh_buyback_ledger(
        sync_contracts=True,
        sync_sell_orders=False,
        snapshot_hangar=False,
        refresh_metrics=False,
        seed_allowlist=False,
    )
    result["corporation_contracts"] = synced
    result["contract_flags"] = sync_contract_flags()
    return result


@shared_task
def refresh_buyback_accepted_item_metrics_task():
    """Monday: seed allowlist + demand/stockpile metrics on accepted items."""
    result = refresh_buyback_ledger(
        sync_contracts=False,
        sync_sell_orders=False,
        snapshot_hangar=True,
        refresh_metrics=True,
        seed_allowlist=True,
    )
    logger.info("refresh_buyback_accepted_item_metrics_task done: %s", result)
    return result
