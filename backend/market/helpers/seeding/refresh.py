"""Keep the lists of each market ready, so no visitor waits for them."""

from __future__ import annotations

import logging

from eveonline.models import EveLocation
from market.helpers.seeding.fits import FITS, build_seeding_fits
from market.helpers.seeding.items import ITEMS, build_seeding_items

logger = logging.getLogger(__name__)


def refresh_seeding() -> int:
    """Rebuild the items and fits of every tracked market. One that fails
    keeps its last lists and doesn't stop the others."""
    refreshed = 0
    for location in EveLocation.objects.filter(market_active=True):
        location_id = location.location_id
        try:
            ITEMS.store(build_seeding_items(location), location_id=location_id)
            FITS.store(build_seeding_fits(location), location_id=location_id)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Could not refresh seeding for %s", location_id)
            continue
        refreshed += 1
    return refreshed
