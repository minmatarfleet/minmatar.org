"""GET /market/seeding/markets"""

from typing import Literal

from ninja import Router, Schema

from market.helpers.seeding.markets import seeding_markets

router = Router(tags=["Market"])


class SeedingMarket(Schema):
    key: Literal["home", "staging"]
    # Empty for a deployment staging, which isn't named in public.
    name: str
    tracked: bool


@router.get(
    "/seeding/markets",
    description=(
        "The markets to seed: home, and the staging while we are deployed."
    ),
    response=list[SeedingMarket],
)
def get_seeding_markets(request):
    return seeding_markets()
