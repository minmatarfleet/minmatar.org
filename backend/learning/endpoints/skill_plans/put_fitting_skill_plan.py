"""PUT "fittings/{fitting_id}/skill-plan" (under /manage)."""

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.models import EveFitting
from groups.helpers.feature_access import require_feature
from learning.endpoints.skill_plans.common import (
    FEATURE_SKILLSETS,
    drop_link,
    error,
    link_schema,
    plan_for_link,
    put_link,
)
from learning.manage_schemas import ManageSkillPlanLink
from learning.models import SkillPlanLink
from learning.skill_plan_schemas import ManageFittingSkillPlanRequest

PATH = "fittings/{fitting_id}/skill-plan"
METHOD = "put"
ROUTE_SPEC = {
    "summary": "Set (or clear, with a null plan) a fitting's skill plan.",
    "auth": AuthBearer(),
    "response": {
        200: list[ManageSkillPlanLink],
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
}


def put_fitting_skill_plan(
    request, fitting_id: int, payload: ManageFittingSkillPlanRequest
):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return error("Fitting not found.", 404)
    current = SkillPlanLink.objects.filter(fitting=fitting).select_related(
        "plan", "fitting"
    )
    with transaction.atomic():
        if payload.plan_id is None:
            for link in current:
                drop_link(request.user, link)
        elif not current.filter(plan_id=payload.plan_id).exists():
            plan, failure = plan_for_link(payload.plan_id)
            if failure:
                return failure
            put_link(
                request.user,
                plan,
                SkillPlanLink.KIND_REQUIRED,
                fitting=fitting,
            )
    links = SkillPlanLink.objects.filter(fitting=fitting).select_related(
        "plan", "fitting"
    )
    return [link_schema(link) for link in links]
