"""POST "skillsets/{skillset_id}/links" (under /manage) - link a plan."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.models import EveDoctrine, EveFitting
from groups.helpers.feature_access import require_feature
from learning.endpoints.skill_plans.common import (
    FEATURE_SKILLSETS,
    error,
    link_schema,
    plan_for_link,
    put_link,
)
from learning.manage_schemas import ManageSkillPlanLink
from learning.models import SkillPlanLink
from learning.skill_plan_schemas import ManageSkillPlanLinkRequest

PATH = "skillsets/{skillset_id}/links"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Link a skillset to a doctrine (required or recommended) or "
    "to a fitting.",
    "auth": AuthBearer(),
    "response": {
        200: ManageSkillPlanLink,
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
}


def post_skillset_link(
    request, skillset_id: int, payload: ManageSkillPlanLinkRequest
):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    if (payload.doctrine_id is None) == (payload.fitting_id is None):
        return error("Give a doctrine or a fitting, not both.")
    plan, failure = plan_for_link(skillset_id)
    if failure:
        return failure
    if payload.doctrine_id is not None:
        doctrine = EveDoctrine.objects.filter(pk=payload.doctrine_id).first()
        if doctrine is None:
            return error("Doctrine not found.", 404)
        other = (
            SkillPlanLink.KIND_RECOMMENDED
            if payload.kind == SkillPlanLink.KIND_REQUIRED
            else SkillPlanLink.KIND_REQUIRED
        )
        if SkillPlanLink.objects.filter(
            doctrine=doctrine, kind=other, plan=plan
        ).exists():
            return error("A doctrine can't use one plan for both slots.")
        link = put_link(request.user, plan, payload.kind, doctrine=doctrine)
    else:
        fitting = EveFitting.objects.filter(pk=payload.fitting_id).first()
        if fitting is None:
            return error("Fitting not found.", 404)
        link = put_link(request.user, plan, payload.kind, fitting=fitting)
    return link_schema(link)
