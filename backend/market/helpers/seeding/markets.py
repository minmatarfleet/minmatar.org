"""The markets the page switches between: our staging and the deployment, as
the EVE locations have them."""

from __future__ import annotations

from typing import Literal

from ninja.errors import HttpError

from eveonline.models import EveLocation
from market.helpers.restock import restock_location
from structures.stagings import stagings_for

MARKET_STAGING = "staging"
MARKET_DEPLOYMENT = "deployment"
MarketKey = Literal["staging", "deployment"]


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
    if market == MARKET_STAGING:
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
    staging = seeding_location(MARKET_STAGING, user)
    markets = [
        {
            "key": MARKET_STAGING,
            "name": staging.solar_system_name if staging else "",
            "tracked": staging is not None,
        }
    ]
    deployment = deployment_location(user)
    if deployment is not None and deployment != staging:
        markets.append(
            {
                "key": MARKET_DEPLOYMENT,
                "name": deployment.solar_system_name or deployment.short_name,
                "tracked": deployment.market_active,
            }
        )
    return markets
