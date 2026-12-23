"""POST {fitting_id}/change-requests - preview or submit a fitting edit.

An edit to the tags alone applies at once; anything else waits for review."""

from django.core.exceptions import ValidationError

from app.errors import ErrorResponse
from authentication import AuthBearer
from fittings.eft import parse_eft_header
from fittings.endpoints.change_requests.schemas import (
    ChangePreviewResponse,
    FittingChangeRequest,
)
from fittings.helpers.change_request_api import (
    can_edit_doctrines,
    eft_ship_matches,
    fitting_diffs,
    serialize_request,
    unknown_eft_items,
)
from fittings.helpers.fitting_admin import change_fitting_tags
from fittings.helpers.fitting_changes import (
    build_fitting_payload_from_instance,
    fitting_payload_changed,
    submit_fitting_change_request,
)
from fittings.models import EveFitting

PATH = "{int:fitting_id}/change-requests"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: ChangePreviewResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
}


def eft_error(fitting: EveFitting, eft: str) -> str | None:
    """Why the proposed EFT can't replace the fit's, or None."""
    if not parse_eft_header(eft)[1]:
        return "EFT header must include a fitting name: [Ship, Name]."
    if not eft_ship_matches(fitting, eft):
        return "The EFT must be for the same ship hull."
    unknown = unknown_eft_items(eft)
    if unknown:
        return "Unknown items: " + ", ".join(unknown)
    return None


def _kept(stored: str, sent: str) -> str:
    """The stored text when the sent one only differs in how a browser sends
    it (line endings, spaces at line ends), else the sent text."""

    def lines(text):
        return [line.rstrip() for line in (text or "").strip().splitlines()]

    return stored if lines(stored) == lines(sent) else sent


def post_fitting_change_request(
    request, fitting_id: int, payload: FittingChangeRequest
):
    if not can_edit_doctrines(request.user):
        return 403, {"detail": "You cannot propose fitting changes"}
    fitting = EveFitting.objects.filter(id=fitting_id).first()
    if not fitting:
        return 404, {"detail": "Fitting not found"}

    eft = _kept(fitting.eft_format, payload.eft_format.strip())
    description = _kept(fitting.description, payload.description)
    # An EFT that stays as it is needs no check to change the rest.
    error = None if eft == fitting.eft_format else eft_error(fitting, eft)
    if error:
        return 400, {"detail": error}
    try:
        tags = EveFitting.coerce_tags(payload.tags)
    except ValidationError as exc:
        return 400, {"detail": "; ".join(exc.messages)}
    derived = EveFitting.fitting_name_from_eft(eft)
    if EveFitting.objects.filter(name=derived).exclude(pk=fitting.pk).exists():
        return 400, {"detail": f"A fitting named {derived!r} already exists."}

    proposed = build_fitting_payload_from_instance(fitting)
    proposed.update(
        {"eft_format": eft, "description": description, "tags": tags}
    )
    if not fitting_payload_changed(fitting, proposed):
        return 400, {"detail": "Nothing changed."}
    diffs = fitting_diffs(fitting, proposed)
    if payload.preview:
        return {"diffs": diffs}
    old_tags = fitting.tag_slugs()
    if not fitting_payload_changed(fitting, {**proposed, "tags": old_tags}):
        # Only the tags: those need no review.
        change_fitting_tags(
            request.user,
            fitting.pk,
            add=set(tags) - set(old_tags),
            remove=set(old_tags) - set(tags),
        )
        return {"diffs": diffs, "applied": True}
    try:
        change_request = submit_fitting_change_request(
            fitting,
            change_kind="fitting_versioned",
            payload=proposed,
            user=request.user,
            note=payload.note,
        )
    except PermissionError as exc:
        return 403, {"detail": str(exc)}
    except ValueError as exc:
        return 409, {"detail": str(exc)}
    return {
        "diffs": diffs,
        "request": serialize_request(request.user, "fitting", change_request),
    }
