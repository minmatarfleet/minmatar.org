"""GET "doctrines/{doctrine_id}" (under /skill-plans) - your fit for a doctrine."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.models import EveDoctrine
from learning import skill_plans
from learning.skill_plan_schemas import DoctrineSkillPlans

PATH = "doctrines/{doctrine_id}"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Your characters against a doctrine's skill plans and fits.",
    "auth": AuthBearer(),
    "response": {200: DoctrineSkillPlans, 404: ErrorResponse},
}


def get_doctrine(request, doctrine_id: int):
    doctrine = EveDoctrine.objects.filter(pk=doctrine_id).first()
    if doctrine is None:
        return 404, ErrorResponse(detail="Doctrine not found.")
    return skill_plans.doctrine_view(doctrine, request.user)
