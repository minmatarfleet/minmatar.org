"""One-off changes that wait for a person on the site (#3850, step 4).

A price is a field on a row, so ``manage_hub.assistant_actions`` can save it.
Cancelling an event, inviting a pilot or sending an application isn't. Such
an action is an ordinary ``ChangeTool`` action with an ``approver``:

    Action(("Did the pilot agree to the text?",), approver=THE_PILOT)

Confirming its preview files one request and answers with its page. When the
approver presses Approve, the tool's own plan is worked out again as that
person, compared with what the page showed, and saved with ``plan.save``: the
website's own endpoint, so its checks are for the person who approves.

Nothing is tried out before it is filed: an endpoint that messages Discord
can't be taken back.
"""

from __future__ import annotations

import logging

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from manage_hub import assistant_requests
from manage_hub.assistant_actions import ActionRefused
from manage_hub.assistant_requests import (
    AREA,
    ONE_OFF,
    THE_PILOT,
    RequestRefused,
    approvers,
)
from manage_hub.models import AssistantRequest, AssistantRequestChange

from . import drafts, oauth
from .models import AgentArea, AgentChange
from .refusals import (
    APPROVAL,
    PREVIEW_FIRST,
    REQUESTS_WAITING,
    RuleRefused,
)
from .site_calls import SiteRefused

logger = logging.getLogger(__name__)

# What a plan answers when the site says no.
NOES = (RuleRefused, SiteRefused, ActionRefused)


def _words(error: Exception) -> str:
    return error.what if isinstance(error, RuleRefused) else str(error)


def screen_of(tool) -> str:
    return f"{AREA}{tool.area}"


def key_of(tool, verb: str) -> str:
    return f"{ONE_OFF}{tool.name}.{verb}"[:64]


def _right_away() -> dict[str, tuple]:
    """(tool, verb) of each action done right away without a switch of its
    own, by its key."""
    # Imported here: both import this module.
    # pylint: disable=import-outside-toplevel,cyclic-import
    from . import rules
    from .pilot import CHANGE_TOOLS

    return {
        key_of(tool, verb): (tool, verb)
        for tool in CHANGE_TOOLS
        for verb, action in tool.actions.items()
        if not action.setting and action.starts_as == rules.RIGHT_AWAY
    }


# The area of Admin (manage_hub.screens) that lists a tool of each area.
ADMIN_AREAS = {
    AgentArea.FLEETS: "fleets",
    AgentArea.SHIPS: "ships",
    AgentArea.SRP: "ships",
    AgentArea.TRIBES: "tribes",
    AgentArea.CORPORATIONS: "corporations",
    AgentArea.FREIGHT: "market",
    AgentArea.INDUSTRY: "industry",
    AgentArea.MARKET: "market",
    AgentArea.STRUCTURES: "fleets",
    AgentArea.CAMPAIGNS: "fleets",
    AgentArea.LEARNING: "learning",
    AgentArea.TASKS: "site",
    AgentArea.CONTENT: "content",
}


def right_away_areas() -> dict[str, str]:
    """Each right-away action's area of Admin, by the action's key."""
    return {
        key: ADMIN_AREAS[tool.area] for key, (tool, _) in _right_away().items()
    }


def label_of_key(key: str) -> str:
    """ "Change market tracking: contracts"."""
    if key not in _right_away():
        return key
    tool, verb = _right_away()[key]
    return f"{tool.name.capitalize()}: {verb}".replace("_", " ")


# Asking ------------------------------------------------------------------


def _usually_right_away(tool, verb: str) -> bool:
    """Whether it only waits because of manage_hub.assistant_safety: its
    plan wasn't written for the approval page."""
    # pylint: disable-next=import-outside-toplevel,cyclic-import
    from . import rules

    return verb in tool.actions and (
        tool.actions[verb].mode == rules.RIGHT_AWAY
    )


def _asked_for(tool, verb: str, plan) -> str:
    """What the approver reads as the new value. A right-away plan may count
    or shorten a text, so everything else the assistant sent follows it."""
    if not _usually_right_away(tool, verb):
        return plan.after
    sent = [
        f"{name.replace('_', ' ').capitalize()}: {value}"
        for name, value in plan.args.items()
        if name != tool.verb and str(value) not in plan.after
    ]
    return "\n".join([plan.after, *sent])


def check_room(user, tool, verb: str, plan) -> None:
    """Refuse what couldn't be filed or approved."""
    drafts.check_requests_waiting(user, screen_of(tool))
    same = AssistantRequestChange.objects.filter(
        request__in=AssistantRequest.objects.waiting(),
        action=key_of(tool, verb),
        title=plan.target[:255],
    )
    if plan.approver == THE_PILOT:
        same = same.filter(request__asked_by=user)
        if _usually_right_away(tool, verb):
            # "A new fleet" names every one: only the same ask is a repeat.
            wanted = _asked_for(tool, verb, plan)
            same = [row for row in same if row.new == wanted]
    taken = next((row.request_id for row in same), None)
    if taken:
        raise RuleRefused(
            REQUESTS_WAITING,
            f"Request {taken} already waits for this: {plan.target}. There "
            "is one request at a time for each item.",
            "wait for its answer. If it is this pilot's, withdraw_request "
            "takes it back.",
        )
    if plan.approver == THE_PILOT:
        return
    refused = None
    for approver in approvers(plan.approver):
        try:
            tool.plan(approver, plan.args)
            return
        except NOES as error:
            refused = error
    raise RuleRefused(
        APPROVAL,
        "Nobody who decides on this could approve it"
        + (f": {_words(refused)}" if refused else "."),
        "tell the pilot to do this one on the site.",
    )


def file(tool, change: AgentChange, plan, principal, reason, answers) -> dict:
    """File a confirmed preview as one request."""
    user = principal.user
    with transaction.atomic():
        # Changes by one pilot take turns, so the limits hold.
        User.objects.select_for_update().get(pk=user.pk)
        check_room(user, tool, change.action, plan)
        request = AssistantRequest.objects.create(
            asked_by=user,
            assistant=oauth.client_app_name(principal.grant.client)[:100],
            screen=screen_of(tool),
            approver_group=plan.approver,
        )
        used = AgentChange.objects.filter(
            pk=change.pk, status=AgentChange.Status.PREVIEW
        ).update(
            status=AgentChange.Status.SENT,
            request=request,
            reason=reason,
            answers=answers,
        )
        if not used:
            raise RuleRefused(
                PREVIEW_FIRST,
                "That code was used already. A code works once.",
                "preview the change again.",
            )
        AssistantRequestChange.objects.create(
            request=request,
            action=key_of(tool, change.action),
            target_id=change.pk,
            title=plan.target[:255],
            field="",
            old=plan.before,
            new=_asked_for(tool, change.action, plan),
            why={"reason": reason, "answers": answers},
        )
        if plan.approver != THE_PILOT:
            transaction.on_commit(
                lambda: assistant_requests.tell_approvers(request)
            )
    mine = plan.approver == THE_PILOT
    return {
        "saved": False,
        "request": request.pk,
        "target": plan.target,
        "url": assistant_requests.request_url(request),
        "next": (
            "Nothing has changed yet. Give the pilot this link: they press "
            "Approve there, and only then is it done. No tool can approve it."
            if mine
            else "Nothing has changed yet. The people who decide have a "
            "message on Discord, and the pilot gets one when they answer. "
            "No tool can approve it."
        ),
    }


# Answering ---------------------------------------------------------------


def _again(user, row: AssistantRequestChange):
    """(its tool, the preview, its plan worked out now as this person)."""
    # Imported here: both import this module.
    # pylint: disable=import-outside-toplevel,cyclic-import
    from . import rules
    from .pilot import CHANGE_TOOLS

    change = AgentChange.objects.filter(
        pk=row.target_id, request=row.request_id
    ).first()
    tool = change and next(
        (tool for tool in CHANGE_TOOLS if tool.name == change.tool), None
    )
    if not tool or change.action not in tool.actions:
        raise RequestRefused("This can't be done any more.")
    # It waits for a person already, whatever its mode is by now.
    _, plan = rules.planned(tool, user, change.arguments, waits=True)
    if plan.target[:255] != row.title:
        # A name the assistant typed may fit someone else by now.
        raise RequestRefused(
            f"This was asked for {row.title}, and what was typed now means "
            f"{plan.target}. Turn this down and ask again."
        )
    return tool, change, plan


def value_now(user, row: AssistantRequestChange) -> str:
    """What is saved now, for the page. ActionRefused: it can't be done."""
    try:
        return _again(user, row)[2].before
    except (*NOES, RequestRefused) as error:
        raise ActionRefused(_words(error)) from error


def checked(user, row: AssistantRequestChange, seen: str):
    """The change, ready to save. Refuses when anything moved since the page
    showed it."""
    try:
        tool, change, plan = _again(user, row)
    except NOES as error:
        raise RequestRefused(
            f"{row.title} can't be done: {_words(error)} Nothing was saved."
        ) from error
    if plan.before != seen:
        raise RequestRefused(
            f"{row.title} changed while you were looking. Nothing was "
            "saved: check what it is now and approve again."
        )
    # A right-away plan's words may have today's date or a count in them, which
    # move on their own. The pilot's own ask is the arguments, and they don't.
    if plan.after != row.new and not _usually_right_away(tool, change.action):
        raise RequestRefused(
            f"{row.title} would now be: {plan.after}. That isn't what was "
            "asked for, so nothing was saved. Turn this down and ask again."
        )
    if plan.approver != row.request.approver_group:
        raise RequestRefused("Someone else decides on this now.")
    return change, plan


def save(change: AgentChange, plan) -> None:
    """RequestRefused: the site said no and nothing was done. Any other
    error: nobody can say how far it got."""
    try:
        plan.save()
    except (SiteRefused, ActionRefused) as error:
        AgentChange.objects.filter(pk=change.pk).update(error=str(error)[:300])
        raise RequestRefused(
            f"{plan.target} can't be done: {error} Nothing was saved."
        ) from error
    except Exception:
        AgentChange.objects.filter(pk=change.pk).update(
            status=AgentChange.Status.FAILED, error="Internal error"
        )
        raise
    AgentChange.objects.filter(pk=change.pk).update(
        status=AgentChange.Status.SENT, saved_at=timezone.now(), error=""
    )
