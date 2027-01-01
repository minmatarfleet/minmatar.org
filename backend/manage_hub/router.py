"""The Manage hub API (mounted at /api/manage/)."""

from datetime import datetime
from typing import Any, Optional

from ninja import Router, Schema

from app.errors import ErrorResponse
from audit.models import AuditEntry
from authentication import AuthBearer
from eveonline.models import EvePlayer
from manage_hub import changes
from manage_hub import search as entity_search
from manage_hub.assistant_safety import STOPPED_BY
from manage_hub.assistants_router import WEBSITE_ONLY
from manage_hub.assistants_router import router as assistants_router
from manage_hub.discord_servers_router import (
    router as discord_servers_router,
)
from manage_hub.find import find_settings
from manage_hub.screens import can_reach_any, reachable_screens
from manage_hub.summary import manage_summary

router = Router(tags=["Manage"])
router.add_router("", assistants_router)
router.add_router("", discord_servers_router)


class ManageQueueResponse(Schema):
    key: str
    # The screen key the queue is worked on.
    screen: str
    count: int
    oldest_at: Optional[datetime] = None
    # The first item to look at: a doctrine, corporation, payout code or feed.
    next_label: str = ""
    # "warn" when any count is a problem (failing feeds), else "".
    tone: str = ""


class ManageScreenResponse(Schema):
    key: str
    group: str


class ManageSummaryResponse(Schema):
    # "superuser" or "manager".
    role: str
    screens: list[ManageScreenResponse]
    queues: list[ManageQueueResponse]
    # Sum of the queue counts (the Neocom badge).
    total: int


class ManageEntityMatchResponse(Schema):
    id: str
    name: str
    detail: str = ""
    icon_url: Optional[str] = None


class SettingFoundResponse(Schema):
    screen: str
    # The screen's ?section=, where it has sections.
    section: str
    label: str
    value: Any = None
    # "ISK per m³", "%"; blank when the value says it all.
    unit: str


class ChangeValueResponse(Schema):
    field: str
    label: str
    old: Any = None
    new: Any = None
    # What a person calls the value, when the stored one is an id or a code.
    old_text: Optional[str] = None
    new_text: Optional[str] = None


class ChangeResponse(Schema):
    id: int
    created_at: datetime
    # The screen key, "corporation_settings" or "tribe_group_settings".
    screen: str
    # What it is about. Blank when only the summary says what happened.
    title: str
    summary: str
    action: str
    changes: list[ChangeValueResponse]
    user_name: str
    character_id: Optional[int] = None
    # The assistant it was made with, and who approved it when that isn't
    # the person who asked. `user_name` is who asked.
    assistant: str
    approved_by: str
    can_undo: bool
    undone: bool


class ChangesResponse(Schema):
    changes: list[ChangeResponse]
    # Pass as `before` for the next page; none on the last.
    next_before: Optional[int] = None


CHANGES_PAGE = 30


def _change_responses(entries, user) -> list[ChangeResponse]:
    players = {
        player.user_id: player.primary_character
        for player in EvePlayer.objects.filter(
            user_id__in={entry.user_id for entry in entries}
            | {entry.asked_by_id for entry in entries}
        ).select_related("primary_character")
    }
    rights = changes.SaveRights(user)

    def name_of(user) -> str:
        if user is None:
            return ""
        main = players.get(user.pk)
        return main.character_name if main else user.username

    rows = []
    for entry in entries:
        # Someone asked an assistant, and `entry.user` approved it.
        asker = entry.asked_by or entry.user
        main = players.get(asker.pk) if asker else None
        approved = asker is not None and asker.pk != entry.user_id
        rows.append(
            ChangeResponse(
                id=entry.pk,
                created_at=entry.created_at,
                screen=entry.screen,
                title=entry.title if entry.action else "",
                summary=entry.summary,
                action=entry.action,
                changes=entry.changes or [],
                user_name=name_of(asker)
                or (
                    STOPPED_BY
                    if entry.summary.startswith(f"{STOPPED_BY}: ")
                    else ""
                ),
                character_id=main.character_id if main else None,
                assistant=entry.assistant,
                approved_by=name_of(entry.user) if approved else "",
                can_undo=changes.can_undo(user, entry, rights),
                undone=changes.was_undone(entry),
            )
        )
    return rows


@router.get(
    "/settings",
    response={200: list[SettingFoundResponse]},
    auth=AuthBearer(),
    summary="Settings by name on the screens this user can open",
)
def get_settings(request, q: str):
    return [
        SettingFoundResponse(**vars(row))
        for row in find_settings(request.user, q[:80])
    ]


@router.get(
    "/changes",
    response={200: ChangesResponse},
    auth=AuthBearer(),
    summary="What was changed on the settings screens this user can open",
)
def get_changes(request, before: Optional[int] = None):
    entries = changes.visible_changes(request.user)
    if before is not None:
        entries = entries.filter(pk__lt=before)
    page = list(
        entries.select_related("user", "asked_by", "undone_by")[
            : CHANGES_PAGE + 1
        ]
    )
    rows = page[:CHANGES_PAGE]
    return ChangesResponse(
        changes=_change_responses(rows, request.user),
        next_before=rows[-1].pk if len(page) > CHANGES_PAGE else None,
    )


@router.post(
    "/changes/{change_id}/undo",
    response={
        200: ChangeResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Put back what a change changed; refused if it moved since",
)
def post_undo_change(request, change_id: int):
    # An undo is a change too, and could turn an approval switch off again.
    if getattr(request, "from_assistant", False):
        return 403, ErrorResponse(detail=WEBSITE_ONLY)
    try:
        entry = changes.undo(request.user, change_id)
    except AuditEntry.DoesNotExist:
        return 404, ErrorResponse(detail="Change not found")
    except changes.UndoRefused as error:
        return 409, ErrorResponse(detail=str(error))
    return 200, _change_responses([entry], request.user)[0]


@router.get(
    "/summary",
    response={200: ManageSummaryResponse},
    auth=AuthBearer(),
    summary="The manage screens the user can reach and what waits on them",
)
def get_summary(request):
    return manage_summary(request.user)


@router.get(
    "/search",
    response={
        200: list[ManageEntityMatchResponse],
        400: ErrorResponse,
        403: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Find a system, corporation, alliance, type, ship, location, "
    "character or Discord channel by name",
)
def get_search(request, kind: str, q: str = ""):
    if kind not in entity_search.KINDS:
        return 400, ErrorResponse(
            detail=f"kind must be one of {', '.join(entity_search.KINDS)}"
        )
    if kind in entity_search.MANAGER_KINDS and not can_reach_any(request.user):
        return 403, ErrorResponse(detail="Only managers can search this.")
    # The help tickets settings are the one screen that picks a channel.
    if kind == "discord_channel" and "help_tickets" not in {
        screen.key for screen in reachable_screens(request.user)
    }:
        return 403, ErrorResponse(detail="You can't search channels.")
    return 200, entity_search.search(request.user, kind, q)
