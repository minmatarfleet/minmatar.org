"""Skill plans and fitting readiness for the signed-in pilot.

GET /api/learning/skill-plans/doctrines/{id} and .../fittings/{id}: the
caller's own characters against the doctrine's (or fitting's) skill plans
and fittings. Only the caller's characters are ever read.
"""

from ninja import Router

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.models import EveDoctrine, EveFitting
from learning import skill_plans
from learning.skill_plan_schemas import DoctrineSkillPlans, FittingFlyStatus

router = Router(tags=["Learning Center"], auth=AuthBearer())


@router.get(
    "doctrines/{doctrine_id}",
    response={200: DoctrineSkillPlans, 404: ErrorResponse},
    summary="Your characters against a doctrine's skill plans and fits.",
)
def doctrine_skill_plans(request, doctrine_id: int):
    doctrine = EveDoctrine.objects.filter(pk=doctrine_id).first()
    if doctrine is None:
        return 404, ErrorResponse(detail="Doctrine not found.")
    return skill_plans.doctrine_view(doctrine, request.user)


@router.get(
    "fittings/{fitting_id}",
    response={200: FittingFlyStatus, 404: ErrorResponse},
    summary="Your characters against a fitting's skills and skill plan.",
)
def fitting_skill_plan(request, fitting_id: int):
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, ErrorResponse(detail="Fitting not found.")
    return skill_plans.fitting_view(fitting, request.user)
