"""GET /{fitting_id}/pilots - who in the alliance flies its hull."""

from typing import List

from pydantic import BaseModel

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.helpers.hull_pilots import hull_pilots
from fittings.models import EveFitting
from universe.access import is_alliance_member

PATH = "{int:fitting_id}/pilots"
METHOD = "get"


class HullPilot(BaseModel):
    character_id: int
    name: str
    kills: int
    losses: int


ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: List[HullPilot],
        403: ErrorResponse,
        404: ErrorResponse,
    },
    "summary": "Alliance pilots who fly a fitting's hull",
    "description": (
        "The five with the most kills in the hull over 90 days, whatever "
        "fit they flew. For alliance pilots."
    ),
}


def get_fitting_pilots(request, fitting_id: int):
    if not is_alliance_member(request.user):
        return 403, ErrorResponse(detail="For alliance pilots.")
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, ErrorResponse(detail=f"Fitting not found: {fitting_id}")
    return hull_pilots(fitting.ship_id)
