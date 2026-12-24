"""DELETE "skillsets/{skillset_id}" (under /manage) - delete an unlinked plan."""

from django.db import transaction

from app.errors import ErrorResponse
from audit.helpers import record_audit
from authentication import AuthBearer
from eveonline.models import EveSkillset
from groups.helpers.feature_access import require_feature
from learning import skill_plans
from learning.endpoints.skill_plans.common import (
    FEATURE_SKILLSETS,
    error,
    skillset_schema,
)
from learning.manage_schemas import ManageSkillsetSchema
from learning.models import SkillPlanLink

PATH = "skillsets/{skillset_id}"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Delete a skillset that no doctrine or fitting links to.",
    "auth": AuthBearer(),
    "response": {
        200: ManageSkillsetSchema,
        403: dict,
        404: ErrorResponse,
        409: ErrorResponse,
    },
}


def delete_skillset(request, skillset_id: int):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    skillset = EveSkillset.objects.filter(pk=skillset_id).first()
    if skillset is None:
        return error("Skillset not found.", 404)
    with transaction.atomic():
        if linked := skill_plans.live_links_blocking_delete(skillset):
            return error(
                "This plan is still linked to: " + ", ".join(linked) + ".",
                409,
            )
        # Links left behind by removed doctrines and fittings would block
        # the delete (the plan is protected); they point at nothing live.
        SkillPlanLink.objects.filter(plan=skillset).delete()
        schema = skillset_schema(skillset, [])
        name = skillset.name
        skillset.delete()
        record_audit(
            request.user, f"Deleted skillset {name}", screen="skillsets"
        )
    return schema
