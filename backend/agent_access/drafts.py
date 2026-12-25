"""The draft: changes an assistant worked out that wait to be sent.

A change that needs approval isn't filed when its preview is confirmed. It
goes on the pilot's draft, so several make one request, and ``send_request``
sends them together (request_tools.py). A draft change is an ``AgentChange``
with the status Draft. It lasts a day, and the same item is there once.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from manage_hub.assistant_actions import action_of
from manage_hub.assistant_requests import Ask
from manage_hub.models import AssistantRequest, AssistantRequestChange

from .models import AgentChange, AgentPilotSettings
from .refusals import (
    PREVIEW_FIRST,
    REQUEST_SIZE,
    REQUESTS_WAITING,
    RuleRefused,
)

DRAFT_LASTS = timedelta(days=1)


def ask_of(change: AgentChange) -> Ask:
    return Ask(
        change.ask["action"],
        change.ask["target_id"],
        change.ask["values"],
        why={
            "reason": change.reason,
            "answers": change.answers,
            **change.case,
        },
    )


def as_json(ask: Ask) -> dict:
    return {
        "action": ask.action,
        "target_id": ask.target_id,
        "values": ask.values,
    }


def _places(ask: Ask) -> set:
    return {(ask.action, ask.target_id, name) for name in ask.values}


def in_draft(user, offered=None) -> list[AgentChange]:
    """The pilot's draft, in the order the changes were added; with
    ``offered``, only what those tools put there."""
    rows = AgentChange.objects.filter(
        user=user,
        status=AgentChange.Status.DRAFT,
        expires_at__gt=timezone.now(),
    )
    if offered is not None:
        rows = rows.filter(tool__in=list(offered))
    return list(rows.order_by("pk"))


def draft_code(rows: list[AgentChange]) -> str:
    """Names exactly these changes: sending needs the code of the draft that
    was read back to the pilot."""
    return hashlib.sha256(
        ",".join(str(row.pk) for row in rows).encode()
    ).hexdigest()[:12]


def check_requests_waiting(user, screen: str) -> None:
    most = AgentPilotSettings.get().requests_waiting
    waiting = (
        AssistantRequest.objects.waiting()
        .filter(asked_by=user, screen=screen)
        .count()
    )
    if waiting >= most:
        raise RuleRefused(
            REQUESTS_WAITING,
            f"{waiting} of this pilot's requests wait for the same people. "
            f"The most is {most}.",
            "withdraw_request with one of them (list_requests has them), or "
            "wait for an answer.",
        )


def check_not_waiting(ask: Ask) -> None:
    """One request at a time for each item, whoever asked."""
    taken = (
        AssistantRequestChange.objects.filter(
            request__in=AssistantRequest.objects.waiting(),
            action=ask.action,
            target_id=ask.target_id,
            field__in=list(ask.values),
        )
        .values_list("request_id", "title")
        .first()
    )
    if taken:
        raise RuleRefused(
            REQUESTS_WAITING,
            f"Request {taken[0]} already waits for this: {taken[1]}. There "
            "is one request at a time for each item.",
            "wait for its answer. If it is this pilot's, list_requests has "
            "it and withdraw_request takes it back.",
        )


def check_room(user, ask: Ask) -> None:
    """Refuse what couldn't be sent, before anyone writes a reason for it."""
    screen = action_of(ask.action).screen
    check_not_waiting(ask)
    check_requests_waiting(user, screen)
    most = AgentPilotSettings.get().changes_in_request
    others = [
        row
        for row in in_draft(user)
        if action_of(row.ask["action"]).screen == screen
        and not _places(ask_of(row)) & _places(ask)
    ]
    if len(others) >= most:
        raise RuleRefused(
            REQUEST_SIZE,
            f"The draft has {len(others)} changes for the same people. The "
            f"most in one request is {most}.",
            "send_request with what is there, then start on the rest.",
        )


def keep(change: AgentChange, plan, user, reason: str, answers) -> None:
    """Put a confirmed preview on the draft, in place of an earlier change of
    the same item."""
    with transaction.atomic():
        # Changes by one pilot take turns, so the limits hold.
        User.objects.select_for_update().get(pk=user.pk)
        check_room(user, plan.ask)
        kept = AgentChange.objects.filter(
            pk=change.pk, status=AgentChange.Status.PREVIEW
        ).update(
            status=AgentChange.Status.DRAFT,
            ask=as_json(plan.ask),
            case=plan.ask.why,
            reason=reason,
            answers=answers,
            expires_at=timezone.now() + DRAFT_LASTS,
        )
        if not kept:
            raise RuleRefused(
                PREVIEW_FIRST,
                "That code was used already. A code works once.",
                "preview the change again.",
            )
        replaced = [
            row.pk
            for row in in_draft(user)
            if row.pk != change.pk and _places(ask_of(row)) & _places(plan.ask)
        ]
        AgentChange.objects.filter(pk__in=replaced).update(
            status=AgentChange.Status.DROPPED
        )


def described(rows: list[AgentChange]) -> dict:
    """The draft as an assistant reads it back to the pilot."""
    if not rows:
        return {"changes": [], "code": None}
    return {
        "changes": [
            {
                "id": row.pk,
                "target": row.target,
                "from": row.before,
                "to": row.after,
                "reason": row.reason,
                **row.case,
            }
            for row in rows
        ],
        "code": draft_code(rows),
        "lasts_until": min(row.expires_at for row in rows).isoformat(),
    }
