"""The Discord message for a batch of intel tasks.

The channel may be read by pilots who can't see the structure or the
instructions, so a message names neither. ``intel.tasks`` sends it.
"""

from __future__ import annotations

from app.links import site_url
from eveonline.helpers.characters.identity import primary_refs_for_users
from intel.constants import INTEL_SCOUTS_CODE
from intel.models import IntelTask
from tribes.helpers.publishing import group_role_mention
from tribes.models import TribeGroup

TASKS_PATH = "/intel/tasks"
# Keeps a long batch inside Discord's 4096-character embed description.
MAX_LINES = 40
COLOR = 0x3D7DD8
URGENT_COLOR = 0xD0342C


def _scouts():
    return TribeGroup.objects.filter(
        code=INTEL_SCOUTS_CODE, is_active=True
    ).select_related("tribe")


def alert_group() -> TribeGroup | None:
    """The scouts, when their tasks are to be posted and there is a channel."""
    group = _scouts().filter(intel_task_alerts=True).first()
    if group is None or not group.effective_discord_channel_id:
        return None
    return group


def _asker(user) -> str:
    if user is None:
        return "someone"
    ref = primary_refs_for_users([user.pk]).get(user.pk)
    return ref[1] if ref else user.username


def render(tasks: list[IntelTask]) -> dict:
    """The payload for a batch, which shares its type, urgency and asker."""
    first = tasks[0]
    urgent = first.urgency == IntelTask.Urgency.URGENT
    lines = [
        f"**{task.system_name}**: {task.get_status_display().lower()}"
        for task in tasks[:MAX_LINES]
    ]
    if len(tasks) > MAX_LINES:
        lines.append(f"…and {len(tasks) - MAX_LINES} more")
    lines.append(f"Asked by {_asker(first.created_by)}")

    group = _scouts().first() if urgent else None
    mention = group_role_mention(group) if group else ""
    allowed: dict = {"parse": []}
    if mention:
        allowed["roles"] = [mention[3:-1]]
    return {
        "content": mention,
        "allowed_mentions": allowed,
        "embeds": [
            {
                "title": (
                    f"{first.get_urgency_display()} · "
                    f"{first.get_kind_display()}"
                ),
                "url": site_url(TASKS_PATH),
                "description": "\n".join(lines),
                "color": URGENT_COLOR if urgent else COLOR,
            }
        ],
    }
