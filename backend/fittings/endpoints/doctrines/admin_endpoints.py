"""Doctrine administration (fittings.admin) and proposals (RDY-02, 03, 06,
22-24). Admin routes apply directly and audit; proposal routes file change
requests for the review queue."""

from typing import List

from pydantic import BaseModel, Field

from app.errors import ErrorResponse
from fittings.endpoints.change_requests.schemas import (
    ChangePreviewResponse,
    DoctrineCompositionRequest,
    HistoryVersionResponse,
    RestoreBody,
)
from fittings.endpoints.doctrines.get_doctrine import make_doctrine_response
from fittings.endpoints.doctrines.schemas import DoctrineResponse
from fittings.endpoints.eve_fittings.admin_schemas import (
    RetireProposalBody,
    RetiredItemResponse,
)
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.change_request_api import (
    can_edit_doctrines,
    serialize_request,
)
from fittings.helpers.doctrine_admin import (
    admin_create_doctrine,
    admin_restore_doctrine,
    admin_retire_doctrine,
    admin_set_protection,
    admin_update_doctrine,
)
from fittings.helpers.doctrine_specs import never_approved
from fittings.helpers.fitting_specs import (
    MAX_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_NOTE_LENGTH,
    SpecError,
)
from fittings.helpers.history import (
    doctrine_history,
    restore_doctrine,
)
from fittings.helpers.proposals import (
    ProposalConflict,
    propose_doctrine_retirement,
    propose_new_doctrine,
)
from fittings.models import EveDoctrine

ERRORS = {
    400: ErrorResponse,
    403: ErrorResponse,
    404: ErrorResponse,
    409: ErrorResponse,
}
NOT_ADMIN = {"detail": "You cannot administer doctrines"}
NOT_PROPOSER = {"detail": "You cannot propose doctrine changes"}
NOT_FOUND = {"detail": "Doctrine not found"}


class DoctrineAdminBody(BaseModel):
    name: str = Field(max_length=MAX_NAME_LENGTH)
    type: str = Field(max_length=32)
    description: str = Field(default="", max_length=MAX_DESCRIPTION_LENGTH)
    composition: DoctrineCompositionRequest = DoctrineCompositionRequest()


class DoctrineProposalBody(DoctrineAdminBody):
    note: str = Field(default="", max_length=MAX_NOTE_LENGTH)
    preview: bool = False


class ProtectionBody(BaseModel):
    """The protection level is the doctrine's type."""

    type: str = Field(max_length=32)


def _row(doctrine_id: int):
    """A doctrine (retired too) that is not a never-approved proposal."""
    doctrine = EveDoctrine.all_objects.filter(pk=doctrine_id).first()
    if doctrine is None or (doctrine.retired and never_approved(doctrine)):
        return None
    return doctrine


def _admin_response(doctrine_id: int):
    return make_doctrine_response(EveDoctrine.all_objects.get(pk=doctrine_id))


def post_admin_create(request, payload: DoctrineAdminBody):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    try:
        doctrine = admin_create_doctrine(request.user, payload)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return _admin_response(doctrine.pk)


def _admin_action(request, doctrine_id: int, action, *args, live_only=False):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    doctrine = _row(doctrine_id)
    if doctrine is None or (live_only and doctrine.retired):
        return 404, NOT_FOUND
    try:
        action(request.user, doctrine, *args)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return _admin_response(doctrine_id)


def put_admin_doctrine(request, doctrine_id: int, payload: DoctrineAdminBody):
    return _admin_action(request, doctrine_id, admin_update_doctrine, payload)


def post_admin_protection(request, doctrine_id: int, payload: ProtectionBody):
    """Set the doctrine's protection level (its type)."""
    return _admin_action(
        request, doctrine_id, admin_set_protection, payload.type
    )


def post_admin_retire(request, doctrine_id: int):
    return _admin_action(request, doctrine_id, admin_retire_doctrine)


def post_admin_restore(request, doctrine_id: int):
    return _admin_action(request, doctrine_id, admin_restore_doctrine)


def get_admin_retired(request):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    return [
        {
            "id": doctrine.pk,
            "name": doctrine.name,
            "retired_at": doctrine.deleted.isoformat(),
        }
        for doctrine in EveDoctrine.deleted_objects.all().order_by("name")
        if not never_approved(doctrine)
    ]


def _proposal(request, action, *, checked=False):
    if not checked and not can_edit_doctrines(request.user):
        return 403, NOT_PROPOSER
    try:
        return action()
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    except PermissionError as exc:
        return 403, {"detail": str(exc)}
    except ProposalConflict as exc:
        return 409, {"detail": str(exc)}


def post_doctrine_proposal(request, payload: DoctrineProposalBody):
    """Propose a NEW doctrine. Approval makes it live."""

    def action():
        _, change_request = propose_new_doctrine(request.user, payload)
        if change_request is None:
            return {"diffs": []}
        data = serialize_request(request.user, "doctrine", change_request)
        return {"diffs": data["diffs"], "request": data}

    return _proposal(request, action)


def post_retire_proposal(
    request, doctrine_id: int, payload: RetireProposalBody
):
    """Propose retiring a doctrine."""

    def action():
        doctrine = EveDoctrine.objects.filter(pk=doctrine_id).first()
        if doctrine is None:
            return 404, NOT_FOUND
        change_request = propose_doctrine_retirement(
            request.user, doctrine, payload.note
        )
        data = serialize_request(request.user, "doctrine", change_request)
        return {"diffs": data["diffs"], "request": data}

    return _proposal(request, action)


def get_history(request, doctrine_id: int):
    if not (
        can_edit_doctrines(request.user) or can_admin_fittings(request.user)
    ):
        return 403, NOT_PROPOSER
    doctrine = _row(doctrine_id)
    if doctrine is None:
        return 404, NOT_FOUND
    return doctrine_history(doctrine)


def post_restore(
    request, doctrine_id: int, history_id: int, payload: RestoreBody
):
    """Restore an earlier version as a new change (directly for admins)."""
    admin = can_admin_fittings(request.user)
    if not (admin or can_edit_doctrines(request.user)):
        return 403, NOT_PROPOSER
    doctrine = EveDoctrine.objects.filter(pk=doctrine_id).first()
    if doctrine is None:
        return 404, NOT_FOUND
    row = doctrine.version_history.filter(pk=history_id).first()
    if row is None:
        return 404, {"detail": "Version not found"}

    def action():
        diffs, applied, change_request = restore_doctrine(
            request.user, doctrine, row, admin=admin, note=payload.note
        )
        response = {"diffs": diffs, "applied": applied}
        if change_request is not None:
            response["request"] = serialize_request(
                request.user, "doctrine", change_request
            )
        return response

    return _proposal(request, action, checked=True)


ROUTES = (
    ("post", "admin", post_admin_create, {200: DoctrineResponse, **ERRORS}),
    (
        "get",
        "admin/retired",
        get_admin_retired,
        {200: List[RetiredItemResponse], 403: ErrorResponse},
    ),
    (
        "put",
        "{int:doctrine_id}/admin",
        put_admin_doctrine,
        {200: DoctrineResponse, **ERRORS},
    ),
    (
        "post",
        "{int:doctrine_id}/admin/protection",
        post_admin_protection,
        {200: DoctrineResponse, **ERRORS},
    ),
    (
        "post",
        "{int:doctrine_id}/admin/retire",
        post_admin_retire,
        {200: DoctrineResponse, **ERRORS},
    ),
    (
        "post",
        "{int:doctrine_id}/admin/restore",
        post_admin_restore,
        {200: DoctrineResponse, **ERRORS},
    ),
    (
        "post",
        "proposals",
        post_doctrine_proposal,
        {200: ChangePreviewResponse, **ERRORS},
    ),
    (
        "post",
        "{int:doctrine_id}/retire-proposals",
        post_retire_proposal,
        {200: ChangePreviewResponse, **ERRORS},
    ),
    (
        "get",
        "{int:doctrine_id}/history",
        get_history,
        {200: List[HistoryVersionResponse], **ERRORS},
    ),
    (
        "post",
        "{int:doctrine_id}/history/{int:history_id}/restore",
        post_restore,
        {200: ChangePreviewResponse, **ERRORS},
    ),
)
