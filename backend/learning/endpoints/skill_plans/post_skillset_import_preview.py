"""POST "skillsets/import-preview" (under /manage) - preview EVE plan text."""

from authentication import AuthBearer
from groups.helpers.feature_access import require_feature
from learning import skill_plans
from learning.endpoints.skill_plans.common import FEATURE_SKILLSETS
from learning.manage_schemas import ManageSkillLine
from learning.skill_plan_schemas import (
    ManageSkillImportError,
    ManageSkillImportPreview,
    ManageSkillImportRequest,
)

PATH = "skillsets/import-preview"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Read EVE skill plan text and preview it, saving nothing.",
    "auth": AuthBearer(),
    "response": {200: ManageSkillImportPreview, 403: dict},
}


def post_skillset_import_preview(request, payload: ManageSkillImportRequest):
    if denied := require_feature(request.user, FEATURE_SKILLSETS):
        return denied
    result = skill_plans.parse_plan_text(payload.text)
    return ManageSkillImportPreview(
        skills=[
            ManageSkillLine(name=name, level=level)
            for name, level in result.skills
        ],
        errors=[
            ManageSkillImportError(line=line, text=text, reason=reason)
            for line, text, reason in result.errors
        ],
        warnings=list(dict.fromkeys(result.warnings)),
        total_skill_points=skill_plans.skill_points(result.skills),
    )
