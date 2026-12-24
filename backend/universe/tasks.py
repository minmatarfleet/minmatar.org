from __future__ import annotations

import logging

from app.celery import app
from universe.jump.asks import forget_old
from universe.jump.undock import tell_watchers

logger = logging.getLogger(__name__)


@app.task()
def tell_undock_watchers() -> dict:
    """Hourly, after the warzone was read: tell pilots their capital can
    undock, and forget asks from over a month ago."""
    forgotten = forget_old()
    told = tell_watchers()
    logger.info("Undock alerts: %s sent, %s asks forgotten", told, forgotten)
    return {"told": told, "forgotten": forgotten}
