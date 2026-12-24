"""POST "/me/move" - the caller moves their own open application to another
corporation, with the same answers."""

from django.db import transaction
from django.utils import timezone
from ninja import Schema

from app.errors import ErrorResponse
from applications.models import EveCorporationApplication
from applications.tasks import notify_application_transferred_task
from applications.viewer import move_refusal
from authentication import AuthBearer
from eveonline.models import EveCorporation
from exits.tasks import alert_application

PATH = "/me/move"
METHOD = "post"


class MoveApplicationRequest(Schema):
    corporation_id: int


class MoveApplicationResponse(Schema):
    application_id: int
    corporation_id: int


ROUTE_SPEC = {
    "response": {
        200: MoveApplicationResponse,
        400: ErrorResponse,
        404: ErrorResponse,
    },
    "auth": AuthBearer(),
    "summary": "Move the caller's open application to another corporation",
}


def post_move_application(request, payload: MoveApplicationRequest):
    corporation = EveCorporation.objects.filter(
        corporation_id=payload.corporation_id
    ).first()
    if corporation is None:
        return 404, ErrorResponse(detail="Corporation not found.")
    with transaction.atomic():
        application = (
            EveCorporationApplication.objects.select_for_update()
            .filter(user=request.user, status="pending")
            .order_by("-created_at", "-id")
            .first()
        )
        if application is None:
            return 404, ErrorResponse(detail="You have no open application.")
        refusal = move_refusal(application, corporation)
        if refusal:
            return 400, ErrorResponse(detail=refusal)
        previous_corporation_id = application.corporation_id
        application.corporation_id = corporation.corporation_id
        # Restarts the recruiter clock, as a recruiter's transfer does.
        application.transferred_at = timezone.now()
        application.save(
            update_fields=["corporation_id", "transferred_at", "updated_at"]
        )
    alert_application.delay(application.pk)
    notify_application_transferred_task.delay(
        application.pk, previous_corporation_id, request.user.username
    )
    return 200, MoveApplicationResponse(
        application_id=application.pk,
        corporation_id=application.corporation_id,
    )
