"""GET "fittings/{fitting_id}" (under /skill-plans) - your fit for a fitting."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.models import EveFitting
from learning import skill_plans
from learning.skill_plan_schemas import FittingFlyStatus

PATH = "fittings/{fitting_id}"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Your characters against a fitting's skills and skill plan.",
    "auth": AuthBearer(),
    "response": {200: FittingFlyStatus, 404: ErrorResponse},
}


def get_fitting(request, fitting_id: int):
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, ErrorResponse(detail="Fitting not found.")
    return skill_plans.fitting_view(fitting, request.user)
