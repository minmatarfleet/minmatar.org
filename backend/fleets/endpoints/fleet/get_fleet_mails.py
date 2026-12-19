"""GET /{fleet_id}/mails — the FC's compose options and mail history."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from fleets.endpoints.fleet_mail_schemas import (
    FleetMailBatchResponse,
    FleetMailOverviewResponse,
    FleetMailRefused,
    FleetMailResponse,
    FleetMailSender,
)
from fleets.helpers.fleet_mail import (
    MAX_MAILS_PER_FLEET,
    BODY_MAX_LENGTH,
    SUBJECT_MAX_LENGTH,
    can_mail_fleet,
    character_names,
    mail_summary,
    mails_left,
    recipient_counts,
    sender_characters,
)
from fleets.models import EveFleet

PATH = "/{fleet_id}/mails"
METHOD = "get"
ROUTE_SPEC = {
    "auth": AuthBearer(),
    "response": {
        200: FleetMailOverviewResponse,
        403: ErrorResponse,
        404: None,
    },
    "description": (
        "The FC's mail page: which of their characters can send mail, how "
        "many pilots each recipient choice reaches, how many mails are left "
        "and every mail sent so far with its batches' status. Only the "
        "fleet's FC (a group fleet: its managers) and superusers."
    ),
}


def mail_response(mail) -> FleetMailResponse:
    summary = mail_summary(mail)
    names = character_names(mail.eve_fleet, summary["refused_ids"])
    return FleetMailResponse(
        id=summary["id"],
        subject=summary["subject"],
        sender_character_id=summary["sender_character_id"],
        sender_character_name=summary["sender_character_name"],
        recipients=summary["recipient_filter"],
        role=summary["recipient_role"],
        recipient_count=summary["recipient_count"],
        created_at=summary["created_at"],
        counts=summary["counts"],
        batches=[
            FleetMailBatchResponse(
                id=batch.id,
                status=batch.status,
                recipients=len(batch.recipient_ids),
                attempts=batch.attempts,
                error=batch.error,
                refused=len(batch.refused_ids),
                sent_at=batch.sent_at,
            )
            for batch in summary["batches"]
        ],
        refused_character_ids=summary["refused_ids"],
        refused=[
            FleetMailRefused(
                character_id=character_id,
                character_name=names.get(character_id, str(character_id)),
            )
            for character_id in summary["refused_ids"]
        ],
        can_retry=summary["can_retry"],
    )


def get_fleet_mails(request, fleet_id: int):
    fleet = EveFleet.objects.filter(id=fleet_id).first()
    if not fleet:
        return 404, None
    if not can_mail_fleet(request.user, fleet):
        return 403, ErrorResponse(
            detail="Only this fleet's FC may mail its pilots"
        )
    counts = recipient_counts(fleet)
    roles = counts.pop("roles")
    return FleetMailOverviewResponse(
        can_mail=True,
        mails_left=mails_left(fleet),
        max_mails=MAX_MAILS_PER_FLEET,
        max_subject_length=SUBJECT_MAX_LENGTH,
        max_body_length=BODY_MAX_LENGTH,
        senders=[
            FleetMailSender(**sender)
            for sender in sender_characters(request.user)
        ],
        recipient_counts=counts,
        role_counts=roles,
        mails=[
            mail_response(mail)
            for mail in fleet.mails.prefetch_related("batches")
        ],
    )
