"""How much there is to bring, for the Market card on the landing page."""

from __future__ import annotations

from eveonline.models import EveLocation
from market.helpers.seeding.fits import seeding_fits
from market.helpers.seeding.items import seeding_items


def _amount_set(row: dict) -> bool:
    """One is only "have some", which every tracked row asks for."""
    return (row["wanted"] or 0) > 1


def seeding_count(location: EveLocation) -> dict:
    """The rows Basic shows before anything is unfolded.

    Items that would lose ISK and fits that didn't sell this month are folded,
    unless someone set an amount for them.
    """
    items = seeding_items(location)["items"]
    fits = seeding_fits(location)["fits"]
    return {
        "location_id": location.location_id,
        "location_name": location.solar_system_name,
        "items": sum(
            1
            for row in items
            if row["to_bring"] and (not row["loses_isk"] or _amount_set(row))
        ),
        "ships": sum(
            1
            for row in fits
            if row["missing"] and (row["sold_30d"] > 0 or _amount_set(row))
        ),
    }
