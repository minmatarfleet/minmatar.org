"""When a pilot's assistant, or one of its actions, has to ask first (#3850).

- **Trust is earned.** Three requests turned down in 30 days, and everything
  that pilot's assistant changes needs approval for 30 days.
- **Automatic stop.** Three changes to one action undone in a day set the
  action to Needs approval, and superusers are told.

An action with a switch under Admin, Site, Assistants (``ACTIONS``) then goes
to its approver. Any other is pressed by the pilot who asked, on the approval
page: it may be their own sign-up or setting, which only they can save.
docs/architecture/assistant-actions.md has the rules.
"""

from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from app.links import site_url
from audit.models import AuditEntry
from manage_hub.assistant_actions import ACTIONS, needs_approval
from manage_hub.changes import saving
from manage_hub.models import AssistantActionMode, AssistantRequest
from notifications.service import notify_user
from notifications.types.assistants import ASSISTANT_ACTION_STOPPED

TURNED_DOWN_LIMIT = 3
TURNED_DOWN_WITHIN = timedelta(days=30)
ASKS_FOR = timedelta(days=30)

UNDONE_LIMIT = 3
UNDONE_WITHIN = timedelta(days=1)
# Who the change log says turned the switch.
STOPPED_BY = "Automatic stop"


# --- Trust is earned --------------------------------------------------------


def asks_until(user) -> datetime | None:
    """Until when everything this pilot's assistant changes needs approval.
    None: it doesn't.

    Turning down a request of your own doesn't count."""
    now = timezone.now()
    answered = list(
        AssistantRequest.objects.filter(
            asked_by=user,
            state=AssistantRequest.State.TURNED_DOWN,
            decided_at__gt=now - ASKS_FOR - TURNED_DOWN_WITHIN,
        )
        .exclude(decided_by=F("asked_by"))
        .order_by("decided_at")
        .values_list("decided_at", flat=True)
    )
    ends = [
        last + ASKS_FOR
        for first, last in zip(answered, answered[TURNED_DOWN_LIMIT - 1 :])
        if last - first <= TURNED_DOWN_WITHIN
    ]
    return ends[-1] if ends and ends[-1] > now else None


# --- Automatic stop ---------------------------------------------------------


def stopped() -> set[str]:
    """The actions without a switch of their own that need approval now."""
    return set(
        AssistantActionMode.objects.filter(needs_approval=True)
        .exclude(action__in=ACTIONS)
        .values_list("action", flat=True)
    )


def _undone(action: str, since: datetime) -> int:
    return AuditEntry.objects.filter(
        undoes__assistant_action=action, created_at__gt=since
    ).count()


def stop_if_undone(action: str) -> bool:
    """Set an action to Needs approval once too many of its changes were
    undone. Call it after the undo is committed, so two at once both count.

    What was undone before a superuser last turned the switch is settled."""
    since = timezone.now() - UNDONE_WITHIN
    if _undone(action, since) < UNDONE_LIMIT:
        return False
    with transaction.atomic():
        AssistantActionMode.objects.get_or_create(
            action=action,
            defaults={
                "needs_approval": action in ACTIONS and needs_approval(action)
            },
        )
        mode = AssistantActionMode.objects.select_for_update().get(
            action=action
        )
        turned = (
            AuditEntry.objects.filter(
                target_type=AssistantActionMode._meta.label, target_id=mode.pk
            )
            .order_by("-created_at")
            .values_list("created_at", flat=True)
            .first()
        )
        if turned and turned > since:
            since = turned
        if mode.needs_approval or _undone(action, since) < UNDONE_LIMIT:
            return False
        mode.needs_approval = True
        with saving(None, mode, f"{STOPPED_BY}: {label_of(action)}"):
            mode.save()
        transaction.on_commit(lambda: _tell_superusers(mode))
    return True


def _tell_superusers(mode: AssistantActionMode) -> None:
    for superuser in User.objects.filter(is_superuser=True, is_active=True):
        notify_user(
            superuser,
            ASSISTANT_ACTION_STOPPED,
            {
                "action": label_of(mode.action),
                "count": UNDONE_LIMIT,
                "url": site_url("/admin/assistants/"),
            },
            idempotency_key=(
                f"assistant-stopped:{mode.pk}:"
                f"{mode.updated_at.isoformat()}:{superuser.pk}"
            ),
        )


def label_of(action: str) -> str:
    """What people call an action: its switch's words, or its tool's."""
    if action in ACTIONS:
        return ACTIONS[action].label
    # agent_access builds on this module.
    # pylint: disable-next=import-outside-toplevel
    from agent_access.one_offs import label_of_key

    return label_of_key(action)
