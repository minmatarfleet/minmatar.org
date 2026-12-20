"""PUT "doctrines/{doctrine_id}/skill-plans" (under /manage)."""

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EveSkillset
from fittings.models import EveDoctrine
from groups.helpers.feature_access import require_feature
from learning.endpoints.skill_plans.common import (
    FEATURE_SKILLSETS,
    drop_link,
    error,
    link_schema,
    put_link,
)
from learning.manage_schemas import ManageSkillPlanLink
from learning.models import SkillPlanLink
from learning.skill_plan_schemas import ManageDoctrineSkillPlansRequest

PATH = "doctrines/{doctrine_id}/skill-plans"
METHOD = "put"
ROUTE_SPEC = {
    "summary": "Set a doctrine's required and recommended skill plans.",
    "auth": AuthBearer(),
    "response": {
        200: list[ManageSkillPlanLink],
        400: ErrorResponse,
        403: dict,
        404: ErrorResponse,
    },
}


def put_doctrine_skill_plans(
    request, doctrine_id: int, payload: ManageDoctrineSkillPlansRequest
):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    doctrine = EveDoctrine.objects.filter(pk=doctrine_id).first()
    if doctrine is None:
        return error("Doctrine not found.", 404)
    wanted = {
        SkillPlanLink.KIND_REQUIRED: payload.required_plan_id,
        SkillPlanLink.KIND_RECOMMENDED: payload.recommended_plan_id,
    }
    if (
        payload.required_plan_id is not None
        and payload.required_plan_id == payload.recommended_plan_id
    ):
        return error("A doctrine can't use one plan for both slots.")
    plans = {}
    for kind, plan_id in wanted.items():
        if plan_id is None:
            continue
        existing = SkillPlanLink.objects.filter(
            doctrine=doctrine, kind=kind, plan_id=plan_id
        ).exists()
        plan = EveSkillset.objects.filter(pk=plan_id).first()
        if plan is None:
            return error("Skillset not found.", 404)
        # Keeping a plan that has since been retired is allowed; picking one
        # newly is not.
        if not plan.is_active and not existing:
            return error("A retired skillset can't be linked.")
        plans[kind] = plan
    with transaction.atomic():
        for kind, plan_id in wanted.items():
            current = SkillPlanLink.objects.filter(
                doctrine=doctrine, kind=kind
            ).select_related("plan", "doctrine")
            if plan_id is None:
                for link in current:
                    drop_link(request.user, link)
            elif not current.filter(plan_id=plan_id).exists():
                put_link(request.user, plans[kind], kind, doctrine=doctrine)
    links = SkillPlanLink.objects.filter(doctrine=doctrine).select_related(
        "plan", "doctrine"
    )
    return [link_schema(link) for link in links.order_by("kind")]
