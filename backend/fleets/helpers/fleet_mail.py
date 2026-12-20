"""An FC mails the pilots of their fleet, in game, from their own character.

The site never holds the mail itself: it builds the recipient list, splits it
into batches of at most 50 characters (ESI's limit per mail) and sends each
batch from a Celery task with the FC's own token. See docs/fleets/fc-mail.md.

Rules the code below keeps:

- Who: the fleet's FC (``created_by``), a superuser, and for a tribe group
  fleet the group's managers, and only with the ``fleets.mail`` feature.
- At most ``MAX_MAILS_PER_FLEET`` mails per fleet, counted under a row lock.
- The sender is one of the FC's own characters, holding
  ``esi-mail.send_mail.v1`` (the Executor scope set, asked for on the page).
- ``approved_cost`` is always 0. A recipient who charges for mail (CSPA) is
  refused by ESI and listed for the FC instead of being paid.
- Subjects and bodies are never logged.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Optional

from datetime import timezone as dt_timezone

from django.db import transaction
from django.utils import timezone

from app.links import site_url
from eveonline.client import ERROR_CALLING_ESI, EsiClient
from eveonline.esi_budget import can_spend, note_response, pause_remaining
from eveonline.models import EveCharacter
from eveonline.scopes import scope_names
from fleets.helpers.close_mail import aars_forum_url
from fleets.models import (
    EveFleet,
    EveFleetInstanceMember,
    EveFleetInstanceMemberRole,
    EveFleetMail,
    EveFleetMailBatch,
    EveFleetRoleVolunteer,
    EveFleetShipVolunteer,
)
from groups.helpers.feature_access import can_use_feature
from tribes.helpers.permissions import user_can_manage_group

logger = logging.getLogger(__name__)

FEATURE = "fleets.mail"
MAIL_SCOPE = "esi-mail.send_mail.v1"
# ESI's per-mail limits.
SUBJECT_MAX_LENGTH = 1000
BODY_MAX_LENGTH = 10000
BATCH_SIZE = 50
MAX_MAILS_PER_FLEET = 3
# ESI rate limit group char-social: 600 tokens per 15 minutes per character.
RATE_GROUP = "char-social"
# Seconds between two batches of one mail; a send costs 2 tokens (5 on a
# refusal), so this stays far inside the bucket.
BATCH_SPACING_SECONDS = 10
MAX_RETRIES = 3
# Wait when the app-wide ESI error budget is low: it resets every minute.
ERROR_BUDGET_WAIT_SECONDS = 60
RETRY_BACKOFF_SECONDS = (60, 300, 900)
# ESI's mail spam refusal waits longer.
SPAM_BACKOFF_SECONDS = (300, 900, 1800)
SPAM_MARKERS = ("MailStopSpamming", "520")
CSPA_MARKERS = ("ContactCostNotApproved", "CSPA")
ERROR_MAX_LENGTH = 255

REASON_OK = "ok"
REASON_CSPA = "cspa"
REASON_RETRY = "retry"
REASON_SPAM = "spam"
REASON_PERMANENT = "permanent"

ROLE_CHOICES = dict(EveFleetInstanceMemberRole.ROLE_CHOICES)
FILTERS = dict(EveFleetMail.RECIPIENT_CHOICES)


class FleetMailError(Exception):
    """A request the FC can fix; ``message`` is safe to show them."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


# --- who may mail ----------------------------------------------------------


def can_mail_fleet(user, fleet: EveFleet) -> bool:
    """The fleet's FC, a superuser, or a manager of the fleet's tribe group,
    and only with the feature. Strategic FCs are not enough: they may run
    any fleet, but a mail goes out under the sender's own name."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if not can_use_feature(user, FEATURE):
        return False
    if user.is_superuser or user == fleet.created_by:
        return True
    return bool(
        fleet.host_group_id and user_can_manage_group(user, fleet.host_group)
    )


# --- sender characters -----------------------------------------------------


def can_send_mail(character: EveCharacter) -> bool:
    token = getattr(character, "token", None)
    return bool(token and MAIL_SCOPE in scope_names(token))


def sender_characters(user) -> list[dict]:
    """The user's own characters and whether each can send mail."""
    characters = (
        EveCharacter.objects.filter(user=user)
        .select_related("token")
        .order_by("character_name")
    )
    return [
        {
            "character_id": character.character_id,
            "character_name": character.character_name,
            "can_send": can_send_mail(character),
        }
        for character in characters
    ]


# --- recipients ------------------------------------------------------------


def _member_ids(fleet: EveFleet) -> set[int]:
    return set(
        EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet=fleet
        ).values_list("character_id", flat=True)
    )


def _signed_up_ids(fleet: EveFleet) -> set[int]:
    ids = set(
        EveFleetShipVolunteer.objects.filter(eve_fleet=fleet).values_list(
            "character_id", flat=True
        )
    )
    ids.update(
        EveFleetRoleVolunteer.objects.filter(eve_fleet=fleet).values_list(
            "character_id", flat=True
        )
    )
    return ids


def _role_ids(fleet: EveFleet, role: str) -> set[int]:
    ids = set(
        EveFleetInstanceMemberRole.objects.filter(
            role=role,
            eve_fleet_instance_member__eve_fleet_instance__eve_fleet=fleet,
        ).values_list("eve_fleet_instance_member__character_id", flat=True)
    )
    ids.update(
        EveFleetRoleVolunteer.objects.filter(
            eve_fleet=fleet, role=role
        ).values_list("character_id", flat=True)
    )
    return ids


def recipient_ids(
    fleet: EveFleet, recipient_filter: str, role: str = ""
) -> list[int]:
    """Character ids for a filter, once each, in a stable order."""
    if recipient_filter == EveFleetMail.RECIPIENTS_ALL:
        ids = _member_ids(fleet)
    elif recipient_filter == EveFleetMail.RECIPIENTS_SIGNED_UP:
        ids = _signed_up_ids(fleet)
    elif recipient_filter == EveFleetMail.RECIPIENTS_MISSED:
        ids = _signed_up_ids(fleet) - _member_ids(fleet)
    elif recipient_filter == EveFleetMail.RECIPIENTS_ROLE:
        if role not in ROLE_CHOICES:
            raise FleetMailError("Pick a role to mail")
        ids = _role_ids(fleet, role)
    else:
        raise FleetMailError("Unknown recipients")
    return sorted({int(character_id) for character_id in ids})


def recipient_counts(fleet: EveFleet) -> dict:
    """How many pilots each filter would reach, for the compose form."""
    return {
        "all": len(recipient_ids(fleet, EveFleetMail.RECIPIENTS_ALL)),
        "signed_up": len(
            recipient_ids(fleet, EveFleetMail.RECIPIENTS_SIGNED_UP)
        ),
        "missed": len(recipient_ids(fleet, EveFleetMail.RECIPIENTS_MISSED)),
        "roles": {
            role: len(recipient_ids(fleet, EveFleetMail.RECIPIENTS_ROLE, role))
            for role in ROLE_CHOICES
        },
    }


def split_batches(ids: Iterable[int], size: int = BATCH_SIZE) -> list[list]:
    ids = list(dict.fromkeys(ids))
    return [ids[i : i + size] for i in range(0, len(ids), size)]


# --- body ------------------------------------------------------------------


def fleet_details_text(fleet: EveFleet) -> str:
    """Time (EVE), doctrine, AAR and SRP links, built here and never taken
    from the request, so the FC can't make the site vouch for a link."""
    start = fleet.start_time
    lines = ["", "--", f"Fleet: {fleet.objective or fleet.get_type_display()}"]
    if start:
        stamp = start.astimezone(dt_timezone.utc).strftime("%Y-%m-%d %H:%M")
        lines.append(f"Time: {stamp} EVE")
    if fleet.doctrine_id:
        lines.append(f"Doctrine: {fleet.doctrine.name}")
    lines.append(f"AARs: {aars_forum_url()}")
    lines.append(f"SRP: {site_url('/ships/srp/')}")
    return "\n".join(lines)


def compose_body(fleet: EveFleet, body: str, include_details: bool) -> str:
    text = body.strip()
    if include_details:
        text = f"{text}\n{fleet_details_text(fleet)}"
    if len(text) > BODY_MAX_LENGTH:
        raise FleetMailError(
            f"The mail is longer than {BODY_MAX_LENGTH} characters"
        )
    return text


# --- creating a mail -------------------------------------------------------


def _owned_sender(user, character_id: int) -> EveCharacter:
    character = (
        EveCharacter.objects.filter(user=user, character_id=character_id)
        .select_related("token")
        .first()
    )
    if character is None:
        raise FleetMailError("Send from one of your own characters", 403)
    if not can_send_mail(character):
        raise FleetMailError(
            "That character has not granted the mail scope yet", 400
        )
    return character


def create_mail(
    fleet: EveFleet,
    user,
    *,
    sender_character_id: int,
    subject: str,
    body: str,
    recipient_filter: str,
    role: str = "",
    include_details: bool = False,
) -> EveFleetMail:
    """Validate, record and return the mail with its batches. Raises
    ``FleetMailError``. Nothing is sent here: the endpoint queues
    ``send_fleet_mail_batch`` for each batch (spaced by ``batch_schedule``)
    on commit."""
    subject = (subject or "").strip()
    if not subject:
        raise FleetMailError("Write a subject")
    if len(subject) > SUBJECT_MAX_LENGTH:
        raise FleetMailError(
            f"The subject is longer than {SUBJECT_MAX_LENGTH} characters"
        )
    if not (body or "").strip():
        raise FleetMailError("Write a message")
    sender = _owned_sender(user, sender_character_id)
    text = compose_body(fleet, body, include_details)
    ids = [
        character_id
        for character_id in recipient_ids(fleet, recipient_filter, role)
        if character_id != sender.character_id
    ]
    if not ids:
        raise FleetMailError("There is nobody to mail with that choice")

    with transaction.atomic():
        # Locks the fleet row, so two requests can't both take the last slot.
        EveFleet.objects.select_for_update().get(pk=fleet.pk)
        if fleet.mails.count() >= MAX_MAILS_PER_FLEET:
            raise FleetMailError(
                f"A fleet can send {MAX_MAILS_PER_FLEET} mails at most"
            )
        mail = EveFleetMail.objects.create(
            eve_fleet=fleet,
            sender_user=user,
            sender_character_id=sender.character_id,
            sender_character_name=sender.character_name,
            subject=subject,
            body=text,
            recipient_filter=recipient_filter,
            recipient_role=role if recipient_filter == "role" else "",
            recipient_count=len(ids),
        )
        EveFleetMailBatch.objects.bulk_create(
            [
                EveFleetMailBatch(mail=mail, recipient_ids=batch)
                for batch in split_batches(ids)
            ]
        )
    # The body stays out of the log: who, how many, which subject.
    logger.info(
        "Fleet mail %s: fleet %s, sender %s, %s recipients, subject %r",
        mail.id,
        fleet.id,
        sender.character_id,
        len(ids),
        subject[:80],
    )
    return mail


# --- sending a batch -------------------------------------------------------


def classify(response) -> tuple[str, str]:
    """What an unsuccessful ESI answer means: (reason, short text)."""
    code = int(response.response_code)
    detail = str(getattr(response, "response", "") or "")
    if any(marker in detail for marker in CSPA_MARKERS):
        return REASON_CSPA, "Refused for a CSPA charge"
    if code == 520 or any(marker in detail for marker in SPAM_MARKERS):
        return REASON_SPAM, "ESI asked us to stop mailing for a while"
    if code in (420, 429):
        return REASON_RETRY, f"ESI rate limit ({code})"
    if code == ERROR_CALLING_ESI or code >= 500:
        return REASON_RETRY, f"ESI error ({code})"
    return REASON_PERMANENT, f"ESI refused the mail ({code})"


def backoff_seconds(reason: str, attempt: int) -> int:
    table = (
        SPAM_BACKOFF_SECONDS
        if reason == REASON_SPAM
        else (RETRY_BACKOFF_SECONDS)
    )
    return table[min(max(attempt - 1, 0), len(table) - 1)]


def esi_mail_body(batch: EveFleetMailBatch) -> dict:
    return {
        "subject": batch.mail.subject,
        "body": batch.mail.body,
        # Never pay a recipient's CSPA charge.
        "approved_cost": 0,
        "recipients": [
            {"recipient_id": int(character_id), "recipient_type": "character"}
            for character_id in batch.recipient_ids
        ],
    }


def _split_for_cspa(batch: EveFleetMailBatch) -> Optional[EveFleetMailBatch]:
    """ESI refuses a whole mail when any recipient charges. Halve the batch
    (the other half becomes a new batch) to find who, down to one pilot."""
    ids = list(batch.recipient_ids)
    if len(ids) <= 1:
        return None
    middle = len(ids) // 2
    batch.recipient_ids = ids[:middle]
    sibling = EveFleetMailBatch.objects.create(
        mail=batch.mail, recipient_ids=ids[middle:]
    )
    return sibling


def _sender_still_theirs(mail: EveFleetMail) -> bool:
    return bool(
        mail.sender_user_id
        and EveCharacter.objects.filter(
            character_id=mail.sender_character_id,
            user_id=mail.sender_user_id,
            user__is_active=True,
        ).exists()
    )


def send_batch(batch: EveFleetMailBatch) -> tuple[str, int, list]:
    """One attempt. Updates the batch and returns (reason, wait, new batches
    to queue). ``wait`` is the seconds before the next try for a retry."""
    mail = batch.mail
    if not _sender_still_theirs(mail):
        # Queued mail goes out only under the FC's own, still active
        # account: not after the character moved or the account was shut.
        batch.status = EveFleetMailBatch.STATUS_FAILED
        batch.error = "The sending character is no longer the FC's"
        batch.save(update_fields=["status", "error", "updated_at"])
        return REASON_PERMANENT, 0, []
    pause = pause_remaining(RATE_GROUP, mail.sender_character_id)
    if pause > 0 or not can_spend(RATE_GROUP, mail.sender_character_id):
        # ESI is holding this character's mail bucket, or the app-wide error
        # budget is low (a CSPA split sends many refused mails: each counts
        # toward the 100 errors a minute every feature shares): not an
        # attempt.
        batch.status = EveFleetMailBatch.STATUS_RETRYING
        batch.error = "Waiting for ESI's rate limit"
        batch.save(update_fields=["status", "error", "updated_at"])
        return REASON_RETRY, pause or ERROR_BUDGET_WAIT_SECONDS, []

    batch.attempts += 1
    response = EsiClient(mail.sender_character_id).send_evemail(
        esi_mail_body(batch)
    )
    note_response(RATE_GROUP, mail.sender_character_id, response)
    if response.success():
        batch.status = EveFleetMailBatch.STATUS_SENT
        batch.error = ""
        batch.sent_at = timezone.now()
        batch.save()
        return REASON_OK, 0, []

    reason, text = classify(response)
    batch.error = text[:ERROR_MAX_LENGTH]
    if reason == REASON_CSPA:
        sibling = _split_for_cspa(batch)
        if sibling is not None:
            batch.status = EveFleetMailBatch.STATUS_QUEUED
            batch.attempts -= 1
            batch.error = ""
            batch.save()
            return REASON_CSPA, 0, [batch, sibling]
        batch.status = EveFleetMailBatch.STATUS_FAILED
        batch.refused_ids = list(batch.recipient_ids)
        batch.save()
        return REASON_CSPA, 0, []
    if reason == REASON_PERMANENT or batch.attempts > MAX_RETRIES:
        batch.status = EveFleetMailBatch.STATUS_FAILED
        batch.save()
        return REASON_PERMANENT, 0, []
    batch.status = EveFleetMailBatch.STATUS_RETRYING
    batch.save()
    return reason, backoff_seconds(reason, batch.attempts), []


# --- reading and retrying --------------------------------------------------


def mails_left(fleet: EveFleet) -> int:
    return max(MAX_MAILS_PER_FLEET - fleet.mails.count(), 0)


def failed_batches(mail: EveFleetMail):
    """Batches a retry can help: failed, and not refused for a charge."""
    return mail.batches.filter(
        status=EveFleetMailBatch.STATUS_FAILED, refused_ids=[]
    )


def requeue_failed(mail: EveFleetMail) -> list[EveFleetMailBatch]:
    """Reset failed batches for a fresh round of attempts."""
    batches = list(failed_batches(mail))
    for batch in batches:
        batch.status = EveFleetMailBatch.STATUS_QUEUED
        batch.attempts = 0
        batch.error = ""
        batch.save(update_fields=["status", "attempts", "error", "updated_at"])
    return batches


def batch_schedule(batches: list) -> list[tuple[int, int]]:
    """(batch id, countdown seconds) spacing a mail's batches apart."""
    return [
        (batch.id, index * BATCH_SPACING_SECONDS)
        for index, batch in enumerate(batches)
    ]


def mail_summary(mail: EveFleetMail) -> dict:
    batches = list(mail.batches.all())
    counts = {status: 0 for status, _ in EveFleetMailBatch.STATUS_CHOICES}
    for batch in batches:
        counts[batch.status] = counts.get(batch.status, 0) + 1
    refused = [
        character_id for batch in batches for character_id in batch.refused_ids
    ]
    return {
        "id": mail.id,
        "subject": mail.subject,
        "sender_character_id": mail.sender_character_id,
        "sender_character_name": mail.sender_character_name,
        "recipient_filter": mail.recipient_filter,
        "recipient_role": mail.recipient_role,
        "recipient_count": mail.recipient_count,
        "created_at": mail.created_at,
        "counts": counts,
        "batches": batches,
        "refused_ids": refused,
        "can_retry": any(
            batch.status == EveFleetMailBatch.STATUS_FAILED
            and not batch.refused_ids
            for batch in batches
        ),
    }


def character_names(fleet: EveFleet, ids: Iterable[int]) -> dict[int, str]:
    """Names for pilots of this fleet, from the roster and signups first."""
    wanted = set(ids)
    if not wanted:
        return {}
    names: dict[int, str] = {}
    sources = (
        EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet=fleet, character_id__in=wanted
        ),
        EveFleetShipVolunteer.objects.filter(
            eve_fleet=fleet, character_id__in=wanted
        ),
        EveFleetRoleVolunteer.objects.filter(
            eve_fleet=fleet, character_id__in=wanted
        ),
    )
    for rows in sources:
        for character_id, name in rows.values_list(
            "character_id", "character_name"
        ):
            names.setdefault(character_id, name)
    return names
