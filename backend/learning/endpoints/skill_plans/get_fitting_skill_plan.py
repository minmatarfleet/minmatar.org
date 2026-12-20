"""GET "fittings/{fitting_id}/skill-plan" (under /manage)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.models import EveFitting
from groups.helpers.feature_access import require_feature
from learning.endpoints.skill_plans.common import (
    FEATURE_SKILLSETS,
    error,
    link_schema,
)
from learning.manage_schemas import ManageSkillPlanLink
from learning.models import SkillPlanLink

PATH = "fittings/{fitting_id}/skill-plan"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "A fitting's skill plan link, if it has one.",
    "auth": AuthBearer(),
    "response": {
        200: list[ManageSkillPlanLink],
        403: dict,
        404: ErrorResponse,
    },
}


def get_fitting_skill_plan(request, fitting_id: int):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    if not EveFitting.objects.filter(pk=fitting_id).exists():
        return error("Fitting not found.", 404)
    links = SkillPlanLink.objects.filter(fitting_id=fitting_id).select_related(
        "plan", "fitting"
    )
    return [link_schema(link) for link in links]
