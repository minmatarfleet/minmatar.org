"""Freight Celery tasks: reward checks and the freight group's Discord posts."""

import logging

from app.celery import app
from freight.helpers.discord_posts import (
    announce_new_contracts,
    post_daily_summary,
)
from freight.helpers.reward_check import check_new_contracts
from freight.helpers.system_bank import (
    sync_freight_systems as sync_bank,
)

logger = logging.getLogger(__name__)


@app.task(expires=10 * 60, exclusive=5 * 60)
def announce_new_freight_contracts() -> int:
    """Check new courier contracts' rewards against the calculator, then
    post them to the freight group's channel (when its alerts are on).
    A failed check never holds back the Discord posts."""
    try:
        check_new_contracts()
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception("Freight reward check failed; posting anyway")
    return announce_new_contracts()


@app.task(expires=60 * 60, exclusive=10 * 60, cooldown=6 * 60 * 60)
def post_daily_freight_summary() -> int:
    """Post the outstanding / in-progress freight board once a day."""
    return post_daily_summary()


@app.task(expires=6 * 60 * 60, exclusive=60 * 60)
def sync_freight_systems() -> dict:
    """Keep the freight system bank's details, gate exits and stations."""
    return sync_bank()
