"""POST /{fleet_id}/mails/{mail_id}/retry — send a mail's failed batches again."""

from django.db import transaction

from app.errors import ErrorResponse
from authentication import AuthBearer
from discord.outbox import on_commit_enqueue
from eveonline.models import EveCharacter
from fleets.endpoints.fleet.get_fleet_mails import mail_response
from fleets.endpoints.fleet_mail_schemas import FleetMailResponse
from fleets.helpers.fleet_mail import (
    batch_schedule,
    can_mail_fleet,
    can_send_mail,
    requeue_failed,
)
from fleets.models import EveFleetMail
from fleets.tasks import send_fleet_mail_batch

PATH = "/{fleet_id}/mails/{mail_id}/retry"
METHOD = "post"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: FleetMailResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: None,
    },
    "description": (
        "Send the failed batches of one mail again. Batches ESI refused for "
        "a CSPA charge are not retried. Only the fleet's FC (a group fleet: "
        "its managers) and superusers."
    ),
}


def post_fleet_mail_retry(request, fleet_id: int, mail_id: int):
    mail = (
        EveFleetMail.objects.select_related("eve_fleet")
        .filter(id=mail_id, eve_fleet_id=fleet_id)
        .first()
    )
    if not mail:
        return 404, None
    if not can_mail_fleet(request.user, mail.eve_fleet):
        return 403, ErrorResponse(
            detail="Only this fleet's FC may mail its pilots"
        )
    sender = (
        EveCharacter.objects.filter(
            character_id=mail.sender_character_id, user=request.user
        )
        .select_related("token")
        .first()
    )
    if sender is None or not can_send_mail(sender):
        return 400, ErrorResponse(
            detail="The sending character has not granted the mail scope"
        )
    with transaction.atomic():
        batches = requeue_failed(mail)
        if not batches:
            return 400, ErrorResponse(detail="No failed batch can be retried")
        for batch_id, countdown in batch_schedule(batches):
            on_commit_enqueue(
                send_fleet_mail_batch,
                args=(batch_id,),
                context=f"fleet mail {mail.id}",
                countdown=countdown,
            )
    return 200, mail_response(mail)
