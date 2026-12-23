"""Helpers shared by the doctrines admin and proposal routes."""

from app.errors import ErrorResponse
from fittings.endpoints.doctrines.get_doctrine import (
    PREFETCH,
    make_doctrine_response,
)
from fittings.helpers.admin_access import can_admin_fittings
from fittings.helpers.change_request_api import can_edit_doctrines
from fittings.helpers.doctrine_specs import never_approved
from fittings.helpers.fitting_specs import SpecError
from fittings.helpers.proposals import ProposalConflict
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


def doctrine_row(doctrine_id: int):
    """A doctrine (retired too) that is not a never-approved proposal."""
    doctrine = EveDoctrine.all_objects.filter(pk=doctrine_id).first()
    if doctrine is None or (doctrine.retired and never_approved(doctrine)):
        return None
    return doctrine


def admin_response(doctrine_id: int, user):
    return make_doctrine_response(
        EveDoctrine.all_objects.prefetch_related(*PREFETCH).get(
            pk=doctrine_id
        ),
        user,
    )


def admin_action(request, doctrine_id: int, action, *args, live_only=False):
    if not can_admin_fittings(request.user):
        return 403, NOT_ADMIN
    doctrine = doctrine_row(doctrine_id)
    if doctrine is None or (live_only and doctrine.retired):
        return 404, NOT_FOUND
    try:
        action(request.user, doctrine, *args)
    except SpecError as exc:
        return 400, {"detail": str(exc)}
    return admin_response(doctrine_id, request.user)


def run_proposal(request, action, *, checked=False):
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
