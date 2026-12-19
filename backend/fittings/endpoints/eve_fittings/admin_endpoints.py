"""Fitting administration (fittings.admin) and proposals (RDY-01..06, 22-30).

Admin routes apply their change directly and write an audit entry; the
proposal routes only file change requests for the review queue.
"""

from typing import List

from app.errors import ErrorResponse
from fittings.endpoints.change_requests.schemas import (
    ChangePreviewResponse,
    RestoreBody,
    HistoryVersionResponse,
)
from fittings.endpoints.eve_fittings.admin_schemas import (
    FittingAdminBody,
    FittingAdminResponse,
    FittingProposalBody,
    RefitAdminResponse,
    RefitProposalBody,
    RetireProposalBody,
    RetiredItemResponse,
    SkillOverrideResponse,
    SkillOverridesBody,
    SubstitutionProposalBody,
    SubstitutionResponse,
)
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.change_request_api import (
    can_edit_doctrines,
    fitting_create_diffs,
    serialize_request,
)
from fittings.helpers.fitting_admin import (
    admin_create_fitting,
    admin_restore_fitting,
    admin_retire_fitting,
    admin_set_skill_overrides,
    admin_update_fitting,
)
from fittings.helpers.fitting_specs import SpecError, never_approved
from fittings.helpers.history import fitting_history, restore_fitting
from fittings.helpers.proposals import (
    ProposalConflict,
    propose_fitting_retirement,
    propose_new_fitting,
    propose_refit_change,
    propose_substitution_change,
)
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


def _admin_row(fitting_id: int):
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


def post_admin_create(request, payload: FittingAdminBody):
    """Create a fitting from EFT, with refits, substitutions and pods."""
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    try:
        fitting = admin_create_fitting(request.user, payload)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return make_admin_response(fitting)


def get_admin_fitting(request, fitting_id: int):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    fitting = _admin_row(fitting_id)
    if fitting is None:
        return 404, NOT_FOUND
    return make_admin_response(fitting)


def put_admin_fitting(request, fitting_id: int, payload: FittingAdminBody):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, NOT_FOUND
    try:
        fitting = admin_update_fitting(request.user, fitting, payload)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return make_admin_response(fitting)


def post_admin_retire(request, fitting_id: int):
    """Retire (soft-delete) a fitting. It can be restored."""
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, NOT_FOUND
    admin_retire_fitting(request.user, fitting)
    return make_admin_response(_admin_row(fitting_id))


def post_admin_restore(request, fitting_id: int):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    fitting = _admin_row(fitting_id)
    if fitting is None or fitting.deleted is None:
        return 404, NOT_FOUND
    try:
        admin_restore_fitting(request.user, fitting)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return make_admin_response(_admin_row(fitting_id))


def get_admin_retired(request):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    rows = [
        fitting
        for fitting in EveFitting.deleted_objects.all().order_by("name")
        if not never_approved(fitting)
    ]
    return [
        {
            "id": fitting.pk,
            "name": fitting.name,
            "retired_at": fitting.deleted.isoformat(),
        }
        for fitting in rows
    ]


def put_skill_overrides(request, fitting_id: int, payload: SkillOverridesBody):
    """Replace a fitting's skill overrides (and optionally its fleet job)."""
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, NOT_FOUND
    try:
        fitting = admin_set_skill_overrides(
            request.user, fitting, payload.overrides, payload.capability
        )
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return make_admin_response(fitting)


def post_fitting_proposal(request, payload: FittingProposalBody):
    """Propose a NEW fitting. Approval makes it live."""
    if not can_edit_doctrines(request.user):
        return 403, NOT_PROPOSER
    try:
        proposed, change_request = propose_new_fitting(request.user, payload)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    except PermissionError as exc:
        return 403, {"detail": str(exc)}
    except ProposalConflict as exc:
        return 409, {"detail": str(exc)}
    if change_request is None:
        return {"diffs": fitting_create_diffs(proposed)}
    return {
        "diffs": [],
        "request": serialize_request(request.user, "fitting", change_request),
    }


def _proposal_response(user, change_request):
    data = serialize_request(user, "fitting", change_request)
    return {"diffs": data["diffs"], "request": data}


def _file(request, fitting_id: int, action):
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
    return _proposal_response(request.user, change_request)


def post_retire_proposal(
    request, fitting_id: int, payload: RetireProposalBody
):
    """Propose retiring a fitting."""
    return _file(
        request,
        fitting_id,
        lambda f: propose_fitting_retirement(request.user, f, payload.note),
    )


def post_refit_proposal(request, fitting_id: int, payload: RefitProposalBody):
    """Propose adding, changing or removing a refit."""
    return _file(
        request,
        fitting_id,
        lambda f: propose_refit_change(request.user, f, payload),
    )


def post_substitution_proposal(
    request, fitting_id: int, payload: SubstitutionProposalBody
):
    """Propose adding or removing a module substitution."""
    return _file(
        request,
        fitting_id,
        lambda f: propose_substitution_change(request.user, f, payload),
    )


def get_history(request, fitting_id: int):
    if not (
        can_edit_doctrines(request.user) or can_admin_fittings(request.user)
    ):
        return 403, NOT_PROPOSER
    fitting = _admin_row(fitting_id)
    if fitting is None:
        return 404, NOT_FOUND
    return fitting_history(fitting)


def post_restore(
    request, fitting_id: int, history_id: int, payload: RestoreBody
):
    """Restore an earlier version as a new change (directly for admins)."""
    admin = can_admin_fittings(request.user)
    if not (admin or can_edit_doctrines(request.user)):
        return 403, NOT_PROPOSER
    fitting = EveFitting.objects.filter(pk=fitting_id).first()
    if fitting is None:
        return 404, NOT_FOUND
    row = fitting.version_history.filter(pk=history_id).first()
    if row is None:
        return 404, {"detail": "Version not found"}
    try:
        diffs, applied, change_request = restore_fitting(
            request.user, fitting, row, admin=admin, note=payload.note
        )
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    except PermissionError as exc:
        return 403, {"detail": str(exc)}
    except ProposalConflict as exc:
        return 409, {"detail": str(exc)}
    response = {"diffs": diffs, "applied": applied}
    if change_request is not None:
        response["request"] = serialize_request(
            request.user, "fitting", change_request
        )
    return response


# (method, path, view, response schema map)
ROUTES = (
    (
        "post",
        "admin",
        post_admin_create,
        {200: FittingAdminResponse, **ERRORS},
    ),
    (
        "get",
        "admin/retired",
        get_admin_retired,
        {200: List[RetiredItemResponse], 403: ErrorResponse},
    ),
    (
        "get",
        "{int:fitting_id}/admin",
        get_admin_fitting,
        {200: FittingAdminResponse, **ERRORS},
    ),
    (
        "put",
        "{int:fitting_id}/admin",
        put_admin_fitting,
        {200: FittingAdminResponse, **ERRORS},
    ),
    (
        "post",
        "{int:fitting_id}/admin/retire",
        post_admin_retire,
        {200: FittingAdminResponse, **ERRORS},
    ),
    (
        "post",
        "{int:fitting_id}/admin/restore",
        post_admin_restore,
        {200: FittingAdminResponse, **ERRORS},
    ),
    (
        "put",
        "{int:fitting_id}/skill-overrides",
        put_skill_overrides,
        {200: FittingAdminResponse, **ERRORS},
    ),
    (
        "post",
        "proposals",
        post_fitting_proposal,
        {200: ChangePreviewResponse, **ERRORS},
    ),
    (
        "post",
        "{int:fitting_id}/retire-proposals",
        post_retire_proposal,
        {200: ChangePreviewResponse, **ERRORS},
    ),
    (
        "post",
        "{int:fitting_id}/refit-proposals",
        post_refit_proposal,
        {200: ChangePreviewResponse, **ERRORS},
    ),
    (
        "post",
        "{int:fitting_id}/substitution-proposals",
        post_substitution_proposal,
        {200: ChangePreviewResponse, **ERRORS},
    ),
    (
        "get",
        "{int:fitting_id}/history",
        get_history,
        {200: List[HistoryVersionResponse], **ERRORS},
    ),
    (
        "post",
        "{int:fitting_id}/history/{int:history_id}/restore",
        post_restore,
        {200: ChangePreviewResponse, **ERRORS},
    ),
)
