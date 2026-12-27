"""GET /market/seeding/markets"""

from typing import Literal

from ninja import Router, Schema

from authentication import AuthLenient
from market.helpers.seeding.markets import seeding_markets

router = Router(tags=["Market"])


class SeedingMarket(Schema):
    key: Literal["staging", "deployment"]
    # The system: "Amamake".
    name: str
    tracked: bool


@router.get(
    "/seeding/markets",
    description=(
        "The markets to seed: our staging, and the deployment while there is one, "
        "for a pilot who may know where it is."
    ),
    auth=AuthLenient(),
    response=list[SeedingMarket],
)
def get_seeding_markets(request):
    return seeding_markets(request.user)
