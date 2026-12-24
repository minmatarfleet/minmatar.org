"""The markets the page switches between: home staging and the deployment."""

from __future__ import annotations

from typing import Literal

from ninja.errors import HttpError

from eveonline.models import EveLocation
from market.helpers.restock import restock_location

MARKET_HOME = "home"
MARKET_STAGING = "staging"
MarketKey = Literal["home", "staging"]


def deployment_location() -> EveLocation | None:
    """The staging we are deployed to, when that isn't home."""
    return EveLocation.objects.filter(
        deployment_active=True, staging_active=False
    ).first()


def seeding_location(market: str) -> EveLocation | None:
    """The tracked market behind a key, or None."""
    if market == MARKET_HOME:
        return restock_location()
    location = deployment_location()
    return location if location and location.market_active else None


def seeding_location_or_404(market: str) -> EveLocation:
    location = seeding_location(market)
    if location is None:
        raise HttpError(404, "We don't track this market.")
    return location


def as_shown(market: str, payload: dict) -> dict:
    """The payload as the public page gets it: a deployment is never named."""
    if market == MARKET_HOME:
        return payload
    return {**payload, "location_name": ""}


def seeding_markets() -> list[dict]:
    """The switch. A deployment is never named: the page is public."""
    home = seeding_location(MARKET_HOME)
    markets = [
        {
            "key": MARKET_HOME,
            "name": home.solar_system_name if home else "",
            "tracked": home is not None,
        }
    ]
    staging = deployment_location()
    if staging is not None and staging != home:
        markets.append(
            {
                "key": MARKET_STAGING,
                "name": "",
                "tracked": staging.market_active,
            }
        )
    return markets
