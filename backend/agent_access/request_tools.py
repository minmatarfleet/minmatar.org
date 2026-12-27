"""The pilot's draft and requests: read them, send the draft, take one back
(#3850, step 3).

Nothing here approves anything: only a person does, on the website
(``manage_hub.assistants_router``)."""

from __future__ import annotations

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from manage_hub import assistant_requests
from manage_hub.assistant_actions import (
    ACTIONS,
    needs_approval,
    target_of,
)
from manage_hub.assistant_requests import (
    RequestRefused,
    change_settings,
    sees_values,
)
from manage_hub.assistant_safety import asks_until
from manage_hub.models import AssistantRequest

from . import drafts, oauth, rules, site_calls
from .models import AgentArea, AgentChange
from .refusals import (
    CURRENT_VALUE,
    FITTING_VALUE,
    NO_CHANGE,
    PREVIEW_FIRST,
    SITE,
    RuleRefused,
)
from .setting_tools import show

MOST_LISTED = 20


def _unit(change) -> str:
    action = ACTIONS.get(change.action)
    return action.fields.get(change.field, "") if action else ""


def _hidden(change) -> bool:
    """Is this about a campaign that is undisclosed now?"""
    if not change.action.startswith(assistant_requests.ONE_OFF):
        return False
    asked = AgentChange.objects.filter(
        pk=change.target_id, area=AgentArea.CAMPAIGNS
    ).first()
    return bool(asked) and site_calls.undisclosed_campaign(
        asked.arguments.get("slug", "")
    )


def _change(change, shown: bool) -> dict:
    if _hidden(change):
        return {"title": site_calls.UNNAMED, "outcome": change.outcome}
    return {
        "title": change.title,
        "field": change.field,
        # The answer doesn't open a screen the pilot can't.
        **({"from": show(change.old, _unit(change))} if shown else {}),
        "to": show(change.new, _unit(change)),
        "outcome": change.outcome,
    }


def _request(user, request: AssistantRequest) -> dict:
    shown = sees_values(user, request)
    state = request.state
    if state == AssistantRequest.State.WAITING and not request.is_waiting:
        state = AssistantRequest.State.EXPIRED
    return {
        "id": request.pk,
        "area": assistant_requests.area_name(request.screen),
        "url": assistant_requests.request_url(request),
        "state": state,
        "asked_at": request.created_at.isoformat(),
        "expires_at": request.expires_at.isoformat(),
        "answered_by": (
            assistant_requests.person_name(request.decided_by)
            if request.decided_by
            else None
        ),
        "changes": [
            _change(change, shown) for change in request.changes.all()
        ],
    }


def list_requests(principal, offered: dict) -> dict:
    user = principal.user
    rows = (
        AssistantRequest.objects.filter(asked_by=user)
        .select_related("decided_by")
        .prefetch_related("changes")
        .order_by("-id")[:MOST_LISTED]
    )
    return {
        "draft": drafts.described(drafts.in_draft(user, offered)),
        "requests": [_request(user, row) for row in rows],
    }


def _checked_again(row: AgentChange, user, offered: dict):
    """The draft change, worked out again: the site may have moved, or
    another pilot's request may have been sent first."""
    try:
        drafts.check_not_waiting(drafts.ask_of(row))
        _, plan = rules.planned(offered[row.tool], user, row.arguments)
        if plan.before != row.before:
            raise RuleRefused(
                CURRENT_VALUE,
                f"It is {plan.before} now, not {row.before}.",
                "",
            )
    except RuleRefused as error:
        raise RuleRefused(
            error.rule,
            f"Change {row.pk} on the draft, {row.target}: {error.what} "
            "Nothing was sent.",
            f"withdraw_request with draft_change {row.pk}, or preview it "
            f"again with {row.tool}.",
        ) from error
    # The figures and the warning as they are now.
    row.case = plan.ask.why
    return drafts.ask_of(row)


def _send(principal, code: str, offered: dict) -> dict:
    user = principal.user
    with transaction.atomic():
        User.objects.select_for_update().get(pk=user.pk)
        rows = drafts.in_draft(user, offered)
        if not rows:
            raise RuleRefused(
                NO_CHANGE,
                "There is nothing on the draft.",
                "change something first, such as with change_freight.",
            )
        if code != drafts.draft_code(rows):
            raise RuleRefused(
                PREVIEW_FIRST,
                "That isn't the code of the draft as it is now.",
                "list_requests, read the draft to the pilot, and send it "
                "with the code it has there.",
            )
        keys = {row.ask["action"] for row in rows}
        ask_first = asks_until(user) is not None
        waits = {key for key in keys if ask_first or needs_approval(key)}
        for screen in {ACTIONS[key].screen for key in waits}:
            drafts.check_requests_waiting(user, screen)
        now = sum(row.ask["action"] not in waits for row in rows)
        if now:
            rules.check_left_today(user, now)
        # Two pilots who send the same item take turns, always in this order.
        for key, target_id in sorted(
            {(row.ask["action"], row.ask["target_id"]) for row in rows}
        ):
            target_of(ACTIONS[key], target_id, lock=True)
        asks = [_checked_again(row, user, offered) for row in rows]
        done = change_settings(
            user,
            oauth.client_app_name(principal.grant.client),
            asks,
            ask_first=ask_first,
        )
        saved = {(ask.action, ask.target_id) for ask in done.saved}
        for row in rows:
            if (row.ask["action"], row.ask["target_id"]) in saved:
                row.status = AgentChange.Status.SAVED
                row.saved_at = timezone.now()
            else:
                action = ACTIONS[row.ask["action"]]
                row.status = AgentChange.Status.SENT
                row.request = next(
                    request
                    for request in done.requests
                    if (request.screen, request.approver_group)
                    == (action.screen, action.approver)
                )
            row.save(update_fields=["status", "saved_at", "request", "case"])
    return {
        "sent": [_request(user, request) for request in done.requests],
        "saved_right_away": [
            row.target
            for row in rows
            if row.status == AgentChange.Status.SAVED
        ],
        "next": "Tell the pilot what was sent. The people who decide have a "
        "message on Discord, and the pilot gets one when they answer. "
        "Nothing changes before that, and no tool can approve it.",
    }


def send_request(principal, args: dict, offered: dict):
    return rules.guarded(
        "send_request",
        (),
        principal.user,
        lambda: _send(principal, args["code"], offered),
    )


def _withdraw(principal, args: dict) -> dict:
    user = principal.user
    request_id, change_id = args.get("request_id"), args.get("draft_change")
    if (request_id is None) == (change_id is None):
        raise RuleRefused(
            FITTING_VALUE,
            "It takes back one request or one change on the draft.",
            "the same call with request_id or draft_change, from "
            "list_requests.",
        )
    if change_id is not None:
        with transaction.atomic():
            # Waits for a send that is under way.
            User.objects.select_for_update().get(pk=user.pk)
            dropped = AgentChange.objects.filter(
                pk=change_id, user=user, status=AgentChange.Status.DRAFT
            ).update(status=AgentChange.Status.DROPPED)
        if not dropped:
            raise RuleRefused(
                SITE,
                "The pilot's draft has no such change.",
                "list_requests, and use an id from the draft.",
            )
        return {"withdrawn": True, "draft_change": change_id}
    try:
        request = assistant_requests.withdraw(user, request_id)
    except AssistantRequest.DoesNotExist as error:
        raise RuleRefused(
            SITE,
            "The pilot has no such request.",
            "list_requests, and use the id of one that waits.",
        ) from error
    except RequestRefused as error:
        raise RuleRefused(
            SITE, str(error), "list_requests, to see how it was answered."
        ) from error
    return {"withdrawn": True, "request": _request(user, request)}


def withdraw_request(principal, args: dict):
    return rules.guarded(
        "withdraw_request",
        ("request_id", "draft_change"),
        principal.user,
        lambda: _withdraw(principal, args),
    )
