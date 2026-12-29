"""Keep the lists of each market ready, so no visitor waits for them."""

from __future__ import annotations

import logging

from eveonline.models import EveLocation
from market.helpers.seeding.fits import FITS, build_seeding_fits
from market.helpers.seeding.items import ITEMS, build_seeding_items

logger = logging.getLogger(__name__)


def refresh_seeding() -> int:
    """Rebuild the items and fits of every tracked market, and say how many
    lists were stored. One that fails doesn't stop the others."""
    stored = 0
    for location in EveLocation.objects.filter(market_active=True):
        for rollup, build in (
            (ITEMS, build_seeding_items),
            (FITS, build_seeding_fits),
        ):
            try:
                rollup.store(build(location), location_id=location.location_id)
                stored += 1
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception(
                    "Could not refresh %s",
                    rollup.key(location_id=location.location_id),
                )
    return stored
