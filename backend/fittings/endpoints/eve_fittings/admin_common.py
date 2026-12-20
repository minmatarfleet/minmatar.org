"""Helpers shared by the eve_fittings admin and proposal routes."""

from app.errors import ErrorResponse
from fittings.endpoints.eve_fittings.admin_schemas import (
    FittingAdminResponse,
    RefitAdminResponse,
    SkillOverrideResponse,
    SubstitutionResponse,
)
from fittings.helpers.change_request_api import (
    can_edit_doctrines,
    serialize_request,
)
from fittings.helpers.fitting_specs import SpecError, never_approved
from fittings.helpers.proposals import ProposalConflict
from fittings.models import EveFitting

ERRORS = {
    400: ErrorResponse,
    403: ErrorResponse,
    404: ErrorResponse,
    409: ErrorResponse,
}


NOT_ADMIN = {"detail": "You cannot administer fittings"}


NOT_PROPOSER = {"detail": "You cannot propose fitting changes"}


NOT_FOUND = {"detail": "Fitting not found"}


def admin_row(fitting_id: int):
    """A fitting (retired too) that is not a never-approved proposal."""
    fitting = EveFitting.all_objects.filter(pk=fitting_id).first()
    if fitting is None or (fitting.deleted and never_approved(fitting)):
        return None
    return fitting


def make_admin_response(fitting: EveFitting) -> FittingAdminResponse:
    return FittingAdminResponse(
        id=fitting.pk,
        name=fitting.name,
        ship_id=fitting.ship_id,
        eft_format=fitting.eft_format,
        description=fitting.description,
        tags=fitting.tag_slugs(),
        minimum_pod=fitting.minimum_pod,
        recommended_pod=fitting.recommended_pod,
        pod_ids=sorted(fitting.pods.values_list("pk", flat=True)),
        refits=[
            RefitAdminResponse(
                id=r.pk,
                name=r.name,
                eft_format=r.eft_format,
                description=r.description or "",
            )
            for r in fitting.refits.all()
        ],
        substitutions=[
            SubstitutionResponse(
                preferred_module_id=s.preferred_module_id,
                preferred_module_name=s.preferred_module.name,
                substitute_module_id=s.substitute_module_id,
                substitute_module_name=s.substitute_module.name,
                notes=s.notes,
            )
            for s in fitting.module_substitutions.select_related(
                "preferred_module", "substitute_module"
            )
        ],
        skill_overrides=[
            SkillOverrideResponse(
                skill_id=o.skill_id,
                skill_name=o.skill.name,
                action=o.action,
                tier=o.tier,
                level=o.level,
                note=o.note,
            )
            for o in fitting.skill_overrides.select_related("skill")
        ],
        capability=fitting.capability or "",
        retired=fitting.deleted is not None,
        latest_version=fitting.latest_version,
    )


def proposal_response(user, change_request):
    data = serialize_request(user, "fitting", change_request)
    return {"diffs": data["diffs"], "request": data}


def file_proposal(request, fitting_id: int, action):
    if not can_edit_doctrines(request.user):
        return 403, NOT_PROPOSER
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, NOT_FOUND
    try:
        change_request = action(fitting)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    except PermissionError as exc:
        return 403, {"detail": str(exc)}
    except ProposalConflict as exc:
        return 409, {"detail": str(exc)}
    return proposal_response(request.user, change_request)
