"""POST /{fleet_id}/mails — the FC mails their fleet's pilots."""

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from discord.outbox import on_commit_enqueue
from fleets.endpoints.fleet.get_fleet_mails import mail_response
from fleets.endpoints.fleet_mail_schemas import (
    CreateFleetMailRequest,
    FleetMailResponse,
)
from fleets.helpers.fleet_mail import (
    FleetMailError,
    batch_schedule,
    can_mail_fleet,
    create_mail,
)
from fleets.models import EveFleet
from fleets.tasks import send_fleet_mail_batch

PATH = "/{fleet_id}/mails"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        201: FleetMailResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: None,
    },
    "description": (
        "Mail the fleet's pilots in game from one of the FC's own "
        "characters (needs esi-mail.send_mail.v1). Recipients are split "
        "into mails of 50 and sent in the background; at most 3 mails per "
        "fleet. Only the fleet's FC (a group fleet: its managers) and "
        "superusers."
    ),
}


def post_fleet_mail(request, fleet_id: int, payload: CreateFleetMailRequest):
    fleet = EveFleet.objects.filter(id=fleet_id).first()
    if not fleet:
        return 404, None
    if not can_mail_fleet(request.user, fleet):
        return 403, ErrorResponse(
            detail="Only this fleet's FC may mail its pilots"
        )
    try:
        with transaction.atomic():
            mail = create_mail(
                fleet,
                request.user,
                sender_character_id=payload.sender_character_id,
                subject=payload.subject,
                body=payload.body,
                recipient_filter=payload.recipients.value,
                role=payload.role.value if payload.role else "",
                include_details=payload.include_details,
            )
            for batch_id, countdown in batch_schedule(
                list(mail.batches.all())
            ):
                on_commit_enqueue(
                    send_fleet_mail_batch,
                    args=(batch_id,),
                    context=f"fleet mail {mail.id}",
                    countdown=countdown,
                )
    except FleetMailError as error:
        return error.status, ErrorResponse(detail=error.message)
    return 201, mail_response(mail)
