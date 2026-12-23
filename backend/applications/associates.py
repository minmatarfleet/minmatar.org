"""A CEO brings their corporation into Associates.

The request is the site's record; its help ticket (applications.
associate_tickets) is where people talk. Staff are whoever the BUILD help
category names, the same people the ticket mentions.
See docs/applications/associates.md.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from applications.associate_checks import Checks
from applications.models import AssociateRequest
from discord.outbox import on_commit_enqueue
from eveonline.constants import MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID
from eveonline.models import EveCorporation
from groups.helpers.feature_access import can_use_feature
from help_tickets.helpers.panel import category_user_ids
from help_tickets.models import HelpRequestCategory, HelpTicket

logger = logging.getLogger(__name__)

HELP_CATEGORY_CODE = "build"
# EVE moves an accepted corporation into the alliance a day later.
JOIN_DELAY = timedelta(hours=24)
# An accepted corporation that still isn't in after this didn't join.
JOIN_GRACE = timedelta(days=3)
# A CEO who was told what to fix and never came back.
FIXING_EXPIRES = timedelta(days=14)


class RequestError(Exception):
    """The answer the pilot gets, as a 409."""


def help_category() -> HelpRequestCategory | None:
    return HelpRequestCategory.objects.filter(
        code=HELP_CATEGORY_CODE, is_active=True
    ).first()


def staff_user_ids() -> list[int]:
    category = help_category()
    return category_user_ids(category) if category else []


def can_decide(user) -> bool:
    return user.id in staff_user_ids() or can_use_feature(
        user, "help_tickets.manage"
    )


def _queue(request: AssociateRequest, event: str) -> None:
    # pylint: disable=import-outside-toplevel
    from applications.tasks import (
        open_associate_ticket_task,
        update_associate_ticket_task,
    )
    from taskboard.signals import queue_rule_sync

    if event == "opened":
        on_commit_enqueue(open_associate_ticket_task, (request.pk,), event)
    else:
        on_commit_enqueue(
            update_associate_ticket_task, (request.pk, event), event
        )
    # The staff task opens or closes with the request, not 15 minutes later.
    transaction.on_commit(lambda: queue_rule_sync("accept_associate"))


def ticket_closed_elsewhere(request: AssociateRequest) -> bool:
    """Someone closed the ticket in Discord, so nobody is on it any more."""
    return bool(
        request.is_open
        and request.ticket
        and request.ticket.status == HelpTicket.STATUS_CLOSED
    )


def current_request(user, corporation_id: int) -> AssociateRequest | None:
    """The request the CEO's page is about, or None to start one."""
    request = (
        AssociateRequest.objects.select_related("ticket")
        .filter(user=user, corporation_id=corporation_id)
        .first()
    )
    if request is None or ticket_closed_elsewhere(request):
        return None
    if request.is_open:
        return request
    if (
        request.status == AssociateRequest.STATUS_ACCEPTED
        and timezone.now() < request.status_since + JOIN_GRACE
    ):
        return request
    return None


def _set_status(request, status: str, by=None, reason="", note="") -> None:
    request.status = status
    request.status_since = timezone.now()
    request.fix_reason = reason
    request.fix_note = note
    if by is not None:
        request.decided_by = by
    request.save()


def start_request(user, checks: Checks) -> AssociateRequest:
    """Open a request for a corporation that passed its checks."""
    corporation = checks.corporation
    if not checks.ready:
        raise RequestError("Check again: something changed in EVE.")
    if help_category() is None:
        raise RequestError("We aren't taking corporations right now.")
    current = current_request(user, corporation.corporation_id)
    if current is not None:
        return current
    try:
        with transaction.atomic():
            # Left by a former CEO, or its ticket was closed in Discord.
            for old in AssociateRequest.objects.select_for_update().filter(
                open_corporation_id=corporation.corporation_id
            ):
                _set_status(old, AssociateRequest.STATUS_WITHDRAWN)
                _queue(old, "withdrawn")
            request = AssociateRequest.objects.create(
                corporation_id=corporation.corporation_id,
                corporation_name=corporation.name,
                member_count=corporation.member_count,
                user=user,
                ceo_character_id=corporation.ceo_character_id,
                ceo_name=corporation.ceo_name,
                structures_checked=checks.structures_checked,
            )
            _queue(request, "opened")
    except IntegrityError:
        # The other press of the button won.
        current = current_request(user, corporation.corporation_id)
        if current is None:
            raise RequestError("Try again in a minute.") from None
        return current
    return request


@transaction.atomic
def act(
    request_id: int, action: str, by, *, reason: str = "", note: str = ""
) -> AssociateRequest:
    """One step on a request. The caller checked who may take it."""
    request = (
        AssociateRequest.objects.select_for_update()
        .select_related("user")
        .get(pk=request_id)
    )
    if not request.is_open:
        raise RequestError(
            "It was already accepted."
            if request.status == AssociateRequest.STATUS_ACCEPTED
            else "The CEO withdrew it."
        )
    if action in ("accept", "joined"):
        # "joined": the hourly sweep found it in the alliance already.
        _set_status(request, AssociateRequest.STATUS_ACCEPTED, by)
        _queue(request, "joined" if action == "joined" else "accepted")
    elif action == "send_back":
        if reason not in dict(AssociateRequest.FIX_CHOICES):
            raise RequestError("Pick what the CEO needs to fix.")
        note = note.strip()[:300]
        if reason == AssociateRequest.FIX_OTHER and not note:
            raise RequestError("Say what the CEO needs to fix.")
        _set_status(
            request,
            AssociateRequest.STATUS_FIXING,
            by,
            reason,
            note if reason == AssociateRequest.FIX_OTHER else "",
        )
        _queue(request, "fixing")
    elif action == "fixed":
        if request.status != AssociateRequest.STATUS_FIXING:
            return request
        _set_status(request, AssociateRequest.STATUS_WAITING)
        _queue(request, "fixed")
    else:
        _set_status(request, AssociateRequest.STATUS_WITHDRAWN)
        _queue(request, "withdrawn")
    return request


def sweep_requests() -> dict[str, int]:
    """Hourly: finish the requests that finished without a button.

    A corporation already in Associates was accepted in EVE; a closed ticket
    or a CEO quiet for two weeks ends the request; a ticket Discord refused
    to open is tried again.
    """
    counts = {"accepted": 0, "withdrawn": 0, "reopened": 0}
    now = timezone.now()
    open_requests = list(
        AssociateRequest.objects.filter(
            status__in=AssociateRequest.OPEN_STATUSES
        ).select_related("ticket")
    )
    joined = set(
        EveCorporation.objects.filter(
            corporation_id__in=[r.corporation_id for r in open_requests],
            alliance__alliance_id=MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
        ).values_list("corporation_id", flat=True)
    )
    for request in open_requests:
        quiet = (
            request.status == AssociateRequest.STATUS_FIXING
            and now > request.status_since + FIXING_EXPIRES
        )
        try:
            if request.corporation_id in joined:
                act(request.pk, "joined", None)
                counts["accepted"] += 1
            elif quiet or ticket_closed_elsewhere(request):
                act(request.pk, "withdraw", None)
                counts["withdrawn"] += 1
            elif not request.ticket_message_id:
                _queue(request, "opened")
                counts["reopened"] += 1
        except RequestError:
            # Someone pressed a button while this ran.
            logger.info("Associate request %s moved on", request.pk)
    return counts
