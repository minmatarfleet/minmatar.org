"""GET "doctrines/{doctrine_id}/skill-plans" (under /manage)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.models import EveDoctrine
from groups.helpers.feature_access import require_feature
from learning.endpoints.skill_plans.common import (
    FEATURE_SKILLSETS,
    error,
    link_schema,
)
from learning.manage_schemas import ManageSkillPlanLink
from learning.models import SkillPlanLink

PATH = "doctrines/{doctrine_id}/skill-plans"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "A doctrine's required and recommended skill plans.",
    "auth": AuthBearer(),
    "response": {
        200: list[ManageSkillPlanLink],
        403: dict,
        404: ErrorResponse,
    },
}


def get_doctrine_skill_plans(request, doctrine_id: int):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    if not EveDoctrine.objects.filter(pk=doctrine_id).exists():
        return error("Doctrine not found.", 404)
    links = SkillPlanLink.objects.filter(
        doctrine_id=doctrine_id
    ).select_related("plan", "doctrine")
    return [link_schema(link) for link in links.order_by("kind")]
