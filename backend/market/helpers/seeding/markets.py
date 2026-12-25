"""The markets the page switches between: home staging and the deployment."""

from __future__ import annotations

from typing import Literal

from ninja.errors import HttpError

from eveonline.models import EveLocation
from market.helpers.restock import restock_location
from structures.stagings import stagings_for

MARKET_HOME = "home"
MARKET_STAGING = "staging"
MarketKey = Literal["home", "staging"]


def deployment_location(user) -> EveLocation | None:
    """The staging we are deployed to, for a viewer who may know where."""
    deployments = stagings_for(user).deployments
    if not deployments:
        return None
    return EveLocation.objects.filter(
        location_id=deployments[0]["location_id"]
    ).first()


def seeding_location(market: str, user) -> EveLocation | None:
    """The tracked market behind a key, or None."""
    if market == MARKET_HOME:
        return restock_location()
    location = deployment_location(user)
    return location if location and location.market_active else None


def seeding_location_or_404(market: str, user) -> EveLocation:
    location = seeding_location(market, user)
    if location is None:
        raise HttpError(404, "We don't track this market.")
    return location


def seeding_markets(user) -> list[dict]:
    """The switch: each market by its system's name. The deployment is only
    there for a viewer who may know where it is."""
    home = seeding_location(MARKET_HOME, user)
    markets = [
        {
            "key": MARKET_HOME,
            "name": home.solar_system_name if home else "",
            "tracked": home is not None,
        }
    ]
    staging = deployment_location(user)
    if staging is not None and staging != home:
        markets.append(
            {
                "key": MARKET_STAGING,
                "name": staging.solar_system_name or staging.short_name,
                "tracked": staging.market_active,
            }
        )
    return markets
