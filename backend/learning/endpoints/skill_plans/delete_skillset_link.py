"""DELETE "skillsets/{skillset_id}/links/{link_id}" (under /manage)."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from learning.endpoints.skill_plans.common import (
    FEATURE_SKILLSETS,
    drop_link,
    error,
    link_schema,
)
from learning.manage_schemas import ManageSkillPlanLink
from learning.models import SkillPlanLink

PATH = "skillsets/{skillset_id}/links/{link_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Remove one link from a skillset.",
    "auth": AuthBearer(),
    "response": {200: ManageSkillPlanLink, 403: dict, 404: ErrorResponse},
}


def delete_skillset_link(request, skillset_id: int, link_id: int):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    link = (
        SkillPlanLink.objects.filter(pk=link_id, plan_id=skillset_id)
        .select_related("plan", "doctrine", "fitting")
        .first()
    )
    if link is None:
        return error("Link not found.", 404)
    schema = link_schema(link)
    drop_link(request.user, link)
    return schema
