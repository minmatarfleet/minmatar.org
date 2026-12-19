from typing import List, Optional

from ninja import Router
from pydantic import BaseModel, Field

from app.errors import ErrorResponse
from app.limits import MAX_PASTE_CHARS
from authentication import AuthBearer
from moons.models import EveMoon

from .parser import MoonParsingResult, process_moon_paste
from groups.helpers.feature_access import can_use_feature
from universe.access import can_see_moon_contents

moons_router = Router(tags=["Moons"])
moons_paste_router = Router(tags=["Moons"])


class MoonDetailResponse(BaseModel):
    monthly_revenue: Optional[int]
    reported_by: str


class MoonViewResponse(BaseModel):
    id: int
    system: str
    planet: str
    moon: int
    detail: Optional[MoonDetailResponse]


class CreateMoonFromPasteRequest(BaseModel):
    paste: str = Field(max_length=MAX_PASTE_CHARS)


class MoonSummaryResponse(BaseModel):
    system: str
    scanned_moons: int


@moons_paste_router.post(
    "",
    response={
        200: MoonParsingResult,
        403: ErrorResponse,
    },
    auth=AuthBearer(),
)
def create_moon_from_paste(
    request, moon_paste_request: CreateMoonFromPasteRequest
) -> MoonParsingResult:
    if not can_use_feature(request.user, "moons.manage"):
        return 403, ErrorResponse(
            detail="You do not have permission to add moons"
        )

    results = process_moon_paste(
        moon_paste_request.paste, user_id=request.user.id
    )
    return results


def count_scanned_moons(eve_moons) -> List[MoonSummaryResponse]:
    moon_counts = {}

    for moon in eve_moons:
        if moon.system not in moon_counts:
            moon_counts[moon.system] = 0

        moon_counts[moon.system] += 1

    response = []

    for system, moons in moon_counts.items():
        response.append(
            MoonSummaryResponse(system=system, scanned_moons=moons)
        )

    return response


@moons_router.get(
    "/summary",
    response={
        200: List[MoonSummaryResponse],
        403: ErrorResponse,
    },
    auth=AuthBearer(),
)
def get_moon_summary(request):
    if not can_use_feature(request.user, "moons.view"):
        return 403, ErrorResponse(
            detail="You do not have permission to view moons"
        )

    return count_scanned_moons(EveMoon.objects.all())


@moons_router.get(
    "",
    response={
        200: List[MoonViewResponse],
        403: ErrorResponse,
    },
    auth=AuthBearer(),
)
def get_moons(request, system: str = None):
    if not can_use_feature(request.user, "moons.view"):
        return 403, ErrorResponse(
            detail="You do not have permission to view moons"
        )
    # Everyone with moons.view sees which moons exist; only Strategic FCs,
    # structure managers and superusers see what they are worth.
    view_distribution = can_see_moon_contents(request.user)

    moons = EveMoon.objects.all()
    if system:
        moons = moons.filter(system=system)
    response = []
    for moon in moons:
        if view_distribution:
            if moon.reported_by is None:
                reported_by_user = "{Unknown}"
            else:
                reported_by_user = moon.reported_by.username

            detail = MoonDetailResponse(
                reported_by=reported_by_user,
                monthly_revenue=moon.monthly_revenue,
            )
        else:
            detail = None

        moon_response = MoonViewResponse(
            id=moon.id,
            system=moon.system,
            planet=moon.planet,
            moon=moon.moon,
            detail=detail,
        )

        response.append(moon_response)
    return response
