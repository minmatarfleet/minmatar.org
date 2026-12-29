"""Changes a pilot's assistant asked for: filed, approved, turned down.

A tool calls ``change_settings`` with everything the pilot asked for. What
may be done right away is saved then, as the pilot. The rest waits as one
request for each screen, until one of its approvers decides on the website.
A one-off action, such as cancelling an event, waits here too: it is filed and
saved by agent_access/one_offs.py.
docs/architecture/assistant-actions.md has the rules.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from app.links import site_url
from audit.helpers import with_assistant
from eveonline.helpers.characters.identity import owner_user_ids
from eveonline.models import EveCorporation
from manage_hub.assistant_actions import (
    ACTIONS,
    SUPERUSERS,
    Action,
    ActionRefused,
    action_of,
    as_saved,
    needs_approval,
    save,
    target_of,
    values_now,
)
from manage_hub.find import FIELDS
from manage_hub.models import AssistantRequest, AssistantRequestChange
from manage_hub.screens import reachable_screens
from notifications.service import notify_user
from notifications.types.assistants import (
    ASSISTANT_REQUEST_ANSWERED,
    ASSISTANT_REQUEST_WAITS,
)
from tribes.helpers.chiefs import group_seats
from tribes.models import TribeGroup

State = AssistantRequest.State
Outcome = AssistantRequestChange.Outcome

MAX_CHANGES = 50

logger = logging.getLogger(__name__)

# Who decides, besides a tribe group's code and SUPERUSERS: the pilot who
# asked, the chiefs of one group by its id, and a corporation's CEO and
# directors by its EVE id.
THE_PILOT = "@pilot"
_GROUP = "@group:"
_CORPORATION = "@corporation:"
# A one-off action's key, and its request's screen: an area of the tools.
ONE_OFF = "one_off."
AREA = "area_"


def group_chiefs(group_id: int) -> str:
    return f"{_GROUP}{group_id}"


def corporation_leaders(corporation_id: int) -> str:
    return f"{_CORPORATION}{corporation_id}"


class RequestRefused(Exception):
    """Why a request can't be answered now, in words for the page."""


@dataclass(frozen=True)
class Ask:
    """What a tool wants changed on one row."""

    action: str
    target_id: int
    values: dict[str, Any]
    # What speaks for it, shown to the people who decide.
    why: dict[str, Any] = field(default_factory=dict)


@dataclass
class Asked:
    saved: list[Ask] = field(default_factory=list)
    requests: list[AssistantRequest] = field(default_factory=list)


# --- Who decides ------------------------------------------------------------


def group_of(approver: str) -> TribeGroup | None:
    """The active tribe group whose chiefs decide, if a group does."""
    if approver.startswith(_GROUP):
        which = {"pk": int(approver.removeprefix(_GROUP))}
    elif approver == SUPERUSERS or approver.startswith("@"):
        return None
    else:
        which = {"code": approver}
    return (
        TribeGroup.objects.filter(is_active=True, **which)
        .prefetch_related("chief_seats__user")
        .first()
    )


def corporation_of(approver: str) -> EveCorporation | None:
    """The corporation whose CEO and directors decide, if one's do."""
    if not approver.startswith(_CORPORATION):
        return None
    return EveCorporation.objects.filter(
        corporation_id=int(approver.removeprefix(_CORPORATION))
    ).first()


def _leaders(corporation: EveCorporation) -> list[User]:
    characters = set(
        corporation.directors.values_list("character_id", flat=True)
    )
    if corporation.ceo:
        characters.add(corporation.ceo.character_id)
    return list(
        User.objects.filter(
            pk__in=set(owner_user_ids(characters).values()), is_active=True
        )
    )


def has_leaders(corporation: EveCorporation) -> bool:
    return bool(_leaders(corporation))


def approvers(group_code: str) -> list[User]:
    """The group's chiefs or the corporation's CEO and directors, or
    superusers when there is none. The executor's standing in for a missing
    chief doesn't count here. Nobody for THE_PILOT: that is whoever asked."""
    if group_code == THE_PILOT:
        return []
    corporation = corporation_of(group_code)
    if corporation:
        leaders = _leaders(corporation)
        if leaders:
            return leaders
    elif group := group_of(group_code):
        chiefs = [
            seat.user for seat in group_seats(group) if seat.user.is_active
        ]
        if chiefs:
            return chiefs
    return list(User.objects.filter(is_superuser=True, is_active=True))


def may_answer(user, request: AssistantRequest) -> bool:
    if request.approver_group == THE_PILOT:
        return user.pk == request.asked_by_id
    return user.pk in {
        approver.pk for approver in approvers(request.approver_group)
    }


def sees_values(user, request: AssistantRequest) -> bool:
    """Whether to show what the settings are now. A pilot may ask for a
    change on a screen they can't open; the answer doesn't open it."""
    # A one-off action's values come from the asker's own rights.
    if request.screen.startswith(AREA) and user.pk == request.asked_by_id:
        return True
    return may_answer(user, request) or request.screen in {
        screen.key for screen in reachable_screens(user)
    }


def waiting_for(user) -> list[AssistantRequest]:
    """The requests this person can answer, oldest first."""
    rows = list(
        AssistantRequest.objects.waiting()
        .select_related("asked_by")
        .prefetch_related("changes")
        .order_by("id")
    )
    mine = {
        code: any(person.pk == user.pk for person in approvers(code))
        for code in {row.approver_group for row in rows}
    }
    return [
        row
        for row in rows
        if mine[row.approver_group]
        or (row.approver_group == THE_PILOT and row.asked_by_id == user.pk)
    ]


# --- Asking -----------------------------------------------------------------


# What the screen, and so the search, calls a setting.
FIELD_LABELS = {(field.model, field.name): field.label for field in FIELDS}


def _title(action: Action, target, name: str) -> str:
    title = action.model_setting.title(target)
    # "Freight, Jita → Rens": the request already says Freight.
    title = title.partition(", ")[2]
    if title and name == action.headline:
        return title
    if not title and (action.setting, name) in FIELD_LABELS:
        return FIELD_LABELS[action.setting, name]
    label = action.model_setting.labels.get(name) or str(
        target._meta.get_field(name).verbose_name
    )
    return f"{title}, {label}" if title else label[:1].upper() + label[1:]


def change_settings(
    user, assistant: str, asks: list[Ask], ask_first: bool = False
) -> Asked:
    """Do or file everything one pilot asked for: all of it, or none.

    Whether this pilot may use the tool is the tool's own gate. What is done
    right away also passes the website's check, because it is saved as them.
    What waits is tried out first. A tool must not repeat the ``old`` value
    of a request to a pilot ``sees_values`` refuses. ``ask_first``: all of it
    waits, whatever the switches say (assistant_safety).
    """
    if not asks:
        raise ActionRefused("Nothing to change.")
    if sum(len(ask.values) for ask in asks) > MAX_CHANGES:
        raise ActionRefused(f"Ask for {MAX_CHANGES} changes at most at once.")
    done = Asked()
    waits: dict[tuple[str, str], list[AssistantRequestChange]] = {}
    with transaction.atomic():
        for ask in asks:
            action = action_of(ask.action)
            target = target_of(action, ask.target_id)
            now = values_now(action, target, ask.values)
            values = {
                name: value
                for name, value in as_saved(action, ask.values).items()
                if value != now[name]
            }
            if not values:
                continue
            if not ask_first and not needs_approval(action.key):
                with with_assistant(assistant, action=action.key):
                    _save_checked(user, action, ask.target_id, values)
                done.saved.append(Ask(action.key, ask.target_id, values))
                continue
            _would_save(action, ask.target_id, values)
            rows = waits.setdefault((action.screen, action.approver), [])
            rows += [
                AssistantRequestChange(
                    action=action.key,
                    target_id=ask.target_id,
                    title=_title(action, target, name)[:255],
                    field=name,
                    old=now[name],
                    new=value,
                    why=ask.why,
                )
                for name, value in values.items()
            ]
        for (screen, group), rows in waits.items():
            _no_repeats(rows)
            request = AssistantRequest.objects.create(
                asked_by=user,
                assistant=assistant[:100],
                screen=screen,
                approver_group=group,
            )
            for row in rows:
                row.request = request
            AssistantRequestChange.objects.bulk_create(rows)
            done.requests.append(request)
            transaction.on_commit(
                lambda request=request: tell_approvers(request)
            )
    if not done.saved and not done.requests:
        raise ActionRefused("Those are the values already.")
    return done


class _TriedOut(Exception):
    """Takes the trial save back."""


def would_save(user, ask: Ask, ask_first: bool = False) -> None:
    """Refuse what the site wouldn't take, before a pilot is asked to agree
    to it. Saves nothing."""
    action = action_of(ask.action)
    values = as_saved(action, ask.values)
    if ask_first or needs_approval(action.key):
        _would_save(action, ask.target_id, values)
        return
    try:
        with transaction.atomic():
            _save_checked(user, action, ask.target_id, values)
            raise _TriedOut
    except _TriedOut:
        return


def _would_save(action: Action, target_id: int, values) -> None:
    """Refuse what could never be approved, while the pilot is still there:
    save it as an approver, by the site's own rules, and take that back."""
    refused = ActionRefused("There is nobody to approve this.")
    for approver in approvers(action.approver):
        try:
            with transaction.atomic():
                _save_checked(approver, action, target_id, values)
                raise _TriedOut
        except _TriedOut:
            return
        except ActionRefused as error:
            if str(error) == str(refused):
                break
            refused = error
    raise refused


def _no_repeats(rows) -> None:
    places = {(row.action, row.target_id, row.field) for row in rows}
    if len(places) < len(rows):
        raise ActionRefused("The same value is there twice.")


def _save_checked(user, action: Action, target_id: int, values) -> None:
    """Save, and make sure the site kept what was asked: an endpoint leaves
    a value it can't take as it is."""
    save(user, action, target_of(action, target_id, lock=True), values)
    after = values_now(action, target_of(action, target_id), values)
    for name, value in values.items():
        if after[name] != value:
            raise ActionRefused(f"The site didn't take {name} = {value}.")


# --- Answering --------------------------------------------------------------


def one_off(request: AssistantRequest) -> bool:
    return request.screen.startswith(AREA)


def current_values(request: AssistantRequest, user=None) -> dict[int, Any]:
    """Each change's value now, by the change's id; missing when its row is
    gone. A one-off action is worked out as ``user``, who may answer it."""
    if one_off(request):
        return _one_off_values(request, user)
    now = {}
    targets: dict[tuple[str, int], Any] = {}
    for change in request.changes.all():
        action = ACTIONS.get(change.action)
        if action is None:
            continue
        key = (change.action, change.target_id)
        try:
            if key not in targets:
                targets[key] = target_of(action, change.target_id)
            now[change.pk] = values_now(action, targets[key], [change.field])[
                change.field
            ]
        except ActionRefused:
            targets.pop(key, None)
    return now


def _one_off_values(request: AssistantRequest, user) -> dict[int, Any]:
    # Imported here: agent_access builds on this module.
    # pylint: disable-next=import-outside-toplevel
    from agent_access import one_offs

    now = {}
    for change in request.changes.all():
        if user is None or not may_answer(user, request):
            now[change.pk] = change.old
            continue
        try:
            now[change.pk] = one_offs.value_now(user, change)
        except ActionRefused:
            continue
    return now


def _open(user, request_id: int) -> AssistantRequest:
    """The request, locked, when this person may answer it now."""
    request = AssistantRequest.objects.select_for_update().get(pk=request_id)
    if not may_answer(user, request):
        raise AssistantRequest.DoesNotExist
    if request.state != State.WAITING:
        raise RequestRefused(
            f"This was already {request.get_state_display().lower()}."
        )
    if not request.is_waiting:
        raise RequestRefused("This request has expired.")
    return request


def _close(request, state, user=None) -> None:
    request.state = state
    request.decided_by = user
    request.decided_at = timezone.now()
    request.save(update_fields=["state", "decided_by", "decided_at"])


def approve(user, request_id: int, seen: dict[int, Any]) -> AssistantRequest:
    """Save the ticked changes, together or not at all.

    ``seen`` has the ticked changes, each with the value the page showed for
    now. One that has moved since stops the whole approval.
    """
    if AssistantRequest.objects.filter(
        pk=request_id, screen__startswith=AREA
    ).exists():
        return _approve_one_off(user, request_id, seen)
    with transaction.atomic():
        request = _open(user, request_id)
        changes = list(request.changes.all())
        ticked = [change for change in changes if change.pk in seen]
        if not ticked or len(ticked) < len(seen):
            raise RequestRefused("Tick at least one change.")
        groups: dict[tuple[str, int], list[AssistantRequestChange]] = {}
        for change in ticked:
            groups.setdefault((change.action, change.target_id), []).append(
                change
            )
        with with_assistant(request.assistant, asked_by=request.asked_by):
            for (key, target_id), rows in groups.items():
                _apply(user, key, target_id, rows, seen)
        for change in changes:
            change.outcome = (
                Outcome.SAVED if change.pk in seen else Outcome.LEFT_OUT
            )
        AssistantRequestChange.objects.bulk_update(changes, ["outcome"])
        _close(request, State.APPROVED, user)
        transaction.on_commit(lambda: tell_asker(request))
    return request


def _approve_one_off(user, request_id: int, seen) -> AssistantRequest:
    """Do a one-off action, once.

    The request is closed first and the action done after that is committed:
    it may message Discord or start a task that reads what it saved, and two
    clicks must not do it twice. When the site says no, the request waits
    again.
    """
    # pylint: disable-next=import-outside-toplevel
    from agent_access import one_offs

    with transaction.atomic():
        request = _open(user, request_id)
        row = request.changes.get()
        if set(seen) != {row.pk}:
            raise RequestRefused("Tick at least one change.")
        change, plan = one_offs.checked(user, row, seen[row.pk])
        row.outcome = Outcome.SAVED
        row.save(update_fields=["outcome"])
        _close(request, State.APPROVED, user)
    try:
        with with_assistant(request.assistant, asked_by=request.asked_by):
            one_offs.save(change, plan)
    except RequestRefused:
        with transaction.atomic():
            row.outcome = Outcome.ASKED
            row.save(update_fields=["outcome"])
            request.state = State.WAITING
            request.decided_by = request.decided_at = None
            request.save(update_fields=["state", "decided_by", "decided_at"])
        raise
    except Exception as error:
        # unexpected: it may have been done in part; reach Sentry
        logger.exception("One-off request %s failed", request.pk)
        raise RequestRefused(
            f"{row.title} went wrong and may be done in part. Check it on "
            "the site before you ask for it again."
        ) from error
    if request.approver_group != THE_PILOT:
        tell_asker(request)
    return request


def _apply(user, key, target_id, rows, seen) -> None:
    try:
        action = action_of(key)
        target = target_of(action, target_id, lock=True)
        now = values_now(action, target, [row.field for row in rows])
        for row in rows:
            if now[row.field] != seen[row.pk]:
                raise RequestRefused(
                    f"{row.title} changed while you were looking. "
                    "Nothing was saved: check the new value and approve again."
                )
        left = {
            row.field: row.new for row in rows if row.new != now[row.field]
        }
        # Someone may have set the asked value by hand meanwhile.
        if left:
            _save_checked(user, action, target_id, left)
    except ActionRefused as error:
        raise RequestRefused(
            f"{rows[0].title} can't be saved: {error} Nothing was saved."
        ) from error


def turn_down(user, request_id: int) -> AssistantRequest:
    with transaction.atomic():
        request = _open(user, request_id)
        _leave_out(request)
        _close(request, State.TURNED_DOWN, user)
        if request.approver_group != THE_PILOT:
            transaction.on_commit(lambda: tell_asker(request))
    return request


def withdraw(user, request_id: int) -> AssistantRequest:
    """The pilot who asked takes it back."""
    with transaction.atomic():
        request = AssistantRequest.objects.select_for_update().get(
            pk=request_id, asked_by=user
        )
        if not request.is_waiting:
            raise RequestRefused("This request isn't waiting any more.")
        _leave_out(request)
        _close(request, State.WITHDRAWN, user)
    return request


def expire_overdue() -> int:
    count = 0
    for pk in AssistantRequest.objects.overdue().values_list("pk", flat=True):
        with transaction.atomic():
            request = (
                AssistantRequest.objects.select_for_update()
                .filter(pk=pk, state=State.WAITING)
                .first()
            )
            if request is None:
                continue
            _leave_out(request)
            _close(request, State.EXPIRED)
            transaction.on_commit(lambda request=request: tell_asker(request))
        count += 1
    return count


def _leave_out(request) -> None:
    request.changes.update(outcome=Outcome.LEFT_OUT)


# --- Messages ---------------------------------------------------------------

SCREEN_NAMES = {
    "freight_routes": "Freight",
    "buyback": "Buyback",
    "lp_desk": "LP desk",
    "srp_amounts": "Ship Reimbursement amounts",
    "industry_settings": "Orders and prices",
    "task_rules": "Automatic tasks",
}


def area_name(screen: str) -> str:
    """What the messages and tools call a request's screen."""
    if screen.startswith(AREA):
        from agent_access.models import (  # pylint: disable=import-outside-toplevel
            AgentArea,
        )

        area = screen.removeprefix(AREA)
        return AgentArea(area).label if area in AgentArea.values else area
    return SCREEN_NAMES.get(screen, screen)


def request_url(request: AssistantRequest) -> str:
    return site_url(f"/admin/approve/{request.pk}/")


def person_name(user) -> str:
    player = getattr(user, "eveplayer", None)
    main = player.primary_character if player else None
    return main.character_name if main else user.username


def _count(number: int) -> str:
    return f"{number} change{'' if number == 1 else 's'}"


def _context(request) -> dict:
    return {
        "area": area_name(request.screen),
        "assistant": request.assistant,
        "url": request_url(request),
    }


def tell_approvers(request: AssistantRequest) -> None:
    changes = list(request.changes.all())
    context = {
        **_context(request),
        "asker": person_name(request.asked_by),
        "count": _count(len(changes)),
        "first": changes[0].title,
    }
    for approver in approvers(request.approver_group):
        notify_user(
            approver,
            ASSISTANT_REQUEST_WAITS,
            context,
            idempotency_key=f"assistant-request:{request.pk}:{approver.pk}",
        )


def tell_asker(request: AssistantRequest) -> None:
    left_out = [
        change.title
        for change in request.changes.all()
        if change.outcome == Outcome.LEFT_OUT
    ]
    notify_user(
        request.asked_by,
        ASSISTANT_REQUEST_ANSWERED,
        {
            **_context(request),
            "state": request.state,
            "by": (
                person_name(request.decided_by) if request.decided_by else ""
            ),
            "left_out": left_out,
        },
        idempotency_key=f"assistant-request:{request.pk}:answered",
    )
