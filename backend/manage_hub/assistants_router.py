"""/api/manage/requests and /api/manage/assistants: approving what pilots'
assistants ask for, and choosing which actions have to ask.

Only the website uses these. An assistant's tools call the site's functions
through ``agent_access.site_calls``, whose requests are refused here, so no
tool can approve what an assistant filed or change a mode.
"""

from datetime import datetime
from typing import Any, Optional

from ninja import Router, Schema

from agent_access import one_offs
from app.errors import ErrorResponse
from authentication import AuthBearer
from eveonline.models import EvePlayer
from manage_hub.assistant_actions import ACTIONS, needs_approval
from manage_hub.assistant_safety import label_of
from manage_hub.assistant_requests import (
    RequestRefused,
    approve,
    current_values,
    may_answer,
    one_off,
    sees_values,
    turn_down,
    waiting_for,
    withdraw,
)
from manage_hub.changes import saving
from manage_hub.models import AssistantActionMode, AssistantRequest
from manage_hub.summary import doctrine_changes
from tribes.models import TribeGroup

router = Router(tags=["Manage"])

NOT_FOUND = "This request doesn't exist, or isn't yours to answer."
WEBSITE_ONLY = "Only a person can do this, on the website."


class RequestPersonResponse(Schema):
    name: str
    character_id: Optional[int] = None


class RequestRowResponse(Schema):
    # Nothing for the doctrine and fitting requests, one row that leads to
    # their own review page.
    id: Optional[int] = None
    # The key of an Admin screen (manage_hub/screens.py).
    screen: str
    count: int
    # The only change's title, when there is one.
    title: str
    assistant: str
    created_at: datetime
    asked_by: Optional[RequestPersonResponse] = None


class EvidenceResponse(Schema):
    text: str
    url: str = ""


class RequestWhyResponse(Schema):
    """What the assistant gave for a change. Its words, not proof."""

    reason: str = ""
    # Each of the checklist's questions with the assistant's answer.
    answers: list[str] = []
    # Looked up by the server.
    evidence: list[EvidenceResponse] = []
    # What common hauls or losses cost or pay, before and after.
    effect: list[str] = []
    # Such as a price step bigger than usual.
    warning: str = ""


class RequestChangeResponse(Schema):
    id: int
    title: str
    # The value now, which can differ from the one it had when asked. Both
    # are blank, and hidden is true, for a pilot who can't open its screen.
    now: Any = None
    asked_from: Any = None
    hidden: bool = False
    new: Any = None
    # "text": both values are sentences a person reads.
    unit: str
    # Whether the thing it changes still exists.
    exists: bool
    # "asked", "saved" or "left_out".
    outcome: str
    # Nothing for a pilot who can't open its screen.
    why: Optional[RequestWhyResponse] = None


class RequestResponse(RequestRowResponse):
    # "waiting", "approved", "turned_down", "withdrawn" or "expired".
    state: str
    expires_at: datetime
    decided_at: Optional[datetime] = None
    decided_by: Optional[RequestPersonResponse] = None
    can_answer: bool
    can_withdraw: bool
    changes: list[RequestChangeResponse]


class SeenChange(Schema):
    id: int
    # The value the page showed as the one now.
    now: Any = None


class ApproveBody(Schema):
    changes: list[SeenChange]


class ActionModeResponse(Schema):
    key: str
    label: str
    # The area of Admin it is in.
    area: str
    needs_approval: bool
    # The group whose chiefs approve; blank for superusers.
    approver: str
    # The pilot who asked approves: an action that only has a switch because
    # too many of its changes were undone (manage_hub.assistant_safety).
    by_pilot: bool = False


class ActionModeBody(Schema):
    needs_approval: bool


def _people(users) -> dict[int, RequestPersonResponse]:
    users = {user.pk: user for user in users if user is not None}
    mains = {
        player.user_id: player.primary_character
        for player in EvePlayer.objects.filter(
            user_id__in=users
        ).select_related("primary_character")
        if player.primary_character
    }
    return {
        pk: RequestPersonResponse(
            name=mains[pk].character_name if pk in mains else user.username,
            character_id=mains[pk].character_id if pk in mains else None,
        )
        for pk, user in users.items()
    }


def _row(request, people) -> dict:
    changes = list(request.changes.all())
    return {
        "id": request.pk,
        "screen": request.screen,
        "count": len(changes),
        "title": changes[0].title if len(changes) == 1 else "",
        "assistant": request.assistant,
        "created_at": request.created_at,
        "asked_by": people[request.asked_by_id],
    }


def _detail(user, request) -> RequestResponse:
    people = _people([request.asked_by, request.decided_by])
    waiting = request.is_waiting
    shown = sees_values(user, request)
    now = current_values(request, user) if waiting else {}
    state = request.state
    if state == AssistantRequest.State.WAITING and not waiting:
        state = AssistantRequest.State.EXPIRED
    return RequestResponse(
        **_row(request, people),
        state=state,
        expires_at=request.expires_at,
        decided_at=request.decided_at,
        decided_by=people.get(request.decided_by_id),
        can_answer=waiting and may_answer(user, request),
        can_withdraw=waiting and request.asked_by_id == user.pk,
        changes=[
            RequestChangeResponse(
                id=change.pk,
                title=change.title,
                now=now.get(change.pk, change.old) if shown else None,
                asked_from=change.old if shown else None,
                hidden=not shown,
                new=change.new,
                unit=(
                    ACTIONS[change.action].fields.get(change.field, "")
                    if change.action in ACTIONS
                    else "text" if one_off(request) else ""
                ),
                exists=not waiting or change.pk in now,
                outcome=change.outcome,
                why=(
                    RequestWhyResponse(**change.why)
                    if shown and change.why
                    else None
                ),
            )
            for change in request.changes.all()
        ],
    )


def _find(user, request_id: int) -> Optional[AssistantRequest]:
    """A request for the person who asked and the people who answer it."""
    request = (
        AssistantRequest.objects.select_related("asked_by", "decided_by")
        .prefetch_related("changes")
        .filter(pk=request_id)
        .first()
    )
    if request is None:
        return None
    if user.pk in (request.asked_by_id, request.decided_by_id):
        return request
    return request if may_answer(user, request) else None


@router.get(
    "/requests",
    response={200: list[RequestRowResponse]},
    auth=AuthBearer(),
    summary="What waits for this person to approve",
)
def get_requests(request):
    found = waiting_for(request.user)
    people = _people([row.asked_by for row in found])
    rows = [RequestRowResponse(**_row(row, people)) for row in found]
    doctrines = doctrine_changes(request.user)
    if doctrines.count:
        rows.append(
            RequestRowResponse(
                screen=doctrines.screen,
                count=doctrines.count,
                title=doctrines.next_label if doctrines.count == 1 else "",
                assistant="",
                created_at=doctrines.oldest_at,
            )
        )
    return rows


@router.get(
    "/requests/{request_id}",
    response={200: RequestResponse, 404: ErrorResponse},
    auth=AuthBearer(),
    summary="One assistant request, with each value now and asked for",
)
def get_request(request, request_id: int):
    found = _find(request.user, request_id)
    if found is None:
        return 404, ErrorResponse(detail=NOT_FOUND)
    return 200, _detail(request.user, found)


def _answer(request, request_id: int, answer):
    if getattr(request, "from_assistant", False):
        return 403, ErrorResponse(detail=WEBSITE_ONLY)
    try:
        answer()
    except AssistantRequest.DoesNotExist:
        return 404, ErrorResponse(detail=NOT_FOUND)
    except RequestRefused as error:
        return 409, ErrorResponse(detail=str(error))
    return 200, _detail(request.user, _find(request.user, request_id))


ANSWERS = {
    200: RequestResponse,
    403: ErrorResponse,
    404: ErrorResponse,
    409: ErrorResponse,
}


@router.post(
    "/requests/{request_id}/approve",
    response=ANSWERS,
    auth=AuthBearer(),
    summary="Save the ticked changes of a request, all of them or none",
)
def post_approve_request(request, request_id: int, payload: ApproveBody):
    seen = {change.id: change.now for change in payload.changes}
    return _answer(
        request, request_id, lambda: approve(request.user, request_id, seen)
    )


@router.post(
    "/requests/{request_id}/turn-down",
    response=ANSWERS,
    auth=AuthBearer(),
    summary="Turn down a whole request",
)
def post_turn_down_request(request, request_id: int):
    return _answer(
        request, request_id, lambda: turn_down(request.user, request_id)
    )


@router.post(
    "/requests/{request_id}/withdraw",
    response=ANSWERS,
    auth=AuthBearer(),
    summary="Take back a request you asked for",
)
def post_withdraw_request(request, request_id: int):
    return _answer(
        request, request_id, lambda: withdraw(request.user, request_id)
    )


def _modes() -> list[ActionModeResponse]:
    chosen = dict(
        AssistantActionMode.objects.values_list("action", "needs_approval")
    )
    groups = dict(TribeGroup.objects.values_list("code", "name"))
    return [
        ActionModeResponse(
            key=action.key,
            label=action.label,
            area=action.area,
            needs_approval=chosen.get(action.key, action.needs_approval),
            approver=(
                groups.get(action.approver, "") if action.approver else ""
            ),
        )
        for action in ACTIONS.values()
    ] + [
        ActionModeResponse(
            key=key,
            label=label_of(key),
            area=area,
            needs_approval=chosen[key],
            approver="",
            by_pilot=True,
        )
        for key, area in one_offs.right_away_areas().items()
        if key in chosen
    ]


@router.get(
    "/assistants",
    response={200: list[ActionModeResponse], 403: ErrorResponse},
    auth=AuthBearer(),
    summary="What assistants can change, and what needs approval",
)
def get_assistants(request):
    if not request.user.is_superuser:
        return 403, ErrorResponse(detail="Superusers only.")
    return 200, _modes()


@router.patch(
    "/assistants/{action}",
    response={
        200: list[ActionModeResponse],
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Choose whether an action needs approval, from now on",
)
def patch_assistant_action(request, action: str, payload: ActionModeBody):
    if getattr(request, "from_assistant", False):
        return 403, ErrorResponse(detail=WEBSITE_ONLY)
    if not request.user.is_superuser:
        return 403, ErrorResponse(detail="Superusers only.")
    if action not in {mode.key for mode in _modes()}:
        return 404, ErrorResponse(detail="There is no such action.")
    mode, _ = AssistantActionMode.objects.get_or_create(
        action=action, defaults={"needs_approval": needs_approval(action)}
    )
    mode.needs_approval = payload.needs_approval
    with saving(request.user, mode):
        mode.save()
    return 200, _modes()
