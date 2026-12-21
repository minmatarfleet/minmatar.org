import logging
import re
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from enum import Enum
from typing import List

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from ninja import Router
from pydantic import BaseModel, Field

from app.errors import ErrorResponse
from app.limits import MAX_FITTING_CHARS, MAX_NOTE_CHARS
from authentication import AuthBearer, has_service_account_permission
from discord.models import DiscordUser
from groups.helpers.feature_access import can_use_feature
from intel.services.tasks import claimed_task, delivery_label, link_delivery

from audit.models import AuditEntry
from feed.models import FeedMonitoredSystem
from structures.helpers import (
    get_skyhook_details,
    get_structure_details,
    is_orbital_paste,
    get_generic_details,
)
from structures.repair_window import LONGEST_REPAIR, repair_ends
from structures.reported import solar_system_id
from .models import EveStructure, EveStructurePing, EveStructureTimer

router = Router(tags=["Structures"])
logger = logging.getLogger(__name__)


class EveStructureState(Enum):
    """States for Eve Structures"""

    ANCHORING = "anchoring"
    ARMOR = "armor"
    HULL = "hull"
    UNANCHORING = "unanchoring"


class EveStructureType(Enum):
    """Eve Structure Types"""

    ASTRAHUS = "astrahus"
    FORTIZAR = "fortizar"
    KEEPSTAR = "keepstar"
    RAITARU = "raitaru"
    AZBEL = "azbel"
    SOTIYO = "sotiyo"
    ATHANOR = "athanor"
    TATARA = "tatara"
    TENEBREX_CYNO_JAMMER = "tenebrex_cyno_jammer"
    PHAROLUX_CYNO_BEACON = "pharolux_cyno_beacon"
    ANSIBLEX_JUMP_GATE = "ansiblex_jump_gate"
    ORBITAL_SKYHOOK = "orbital_skyhook"
    METENOX_MOON_DRILL = "metenox_moon_drill"
    PLAYER_OWNED_CUSTOMS_OFFICE = "player_owned_customs_office"
    PLAYER_OWNED_STARBASE = "player_owned_starbase"
    MERCENARY_DEN = "mercenary_den"


class StructureResponse(BaseModel):
    """Response model for structures API"""

    id: int
    name: str
    type: str
    fuel_expires: datetime


class EveStructureTimerRequest(BaseModel):
    """Request model for structure timer API"""

    selected_item_window: str = Field(max_length=MAX_NOTE_CHARS)
    corporation_name: str = Field(max_length=255)
    state: EveStructureState
    type: EveStructureType

    structure_name: str = Field(default=None, max_length=255)
    location: str = Field(default=None, max_length=255)
    timer: datetime = None
    campaign_id: int | None = None
    fitting: str | None = Field(default=None, max_length=MAX_FITTING_CHARS)
    # The intel task this timer is for. A taken task also lets its scout add
    # a timer for its system without the timers feature.
    task_id: int | None = None
    # Set by the Discord bot only: the member who submitted /timer. The API
    # checks that member's rights, not the bot's, and ignores the field from
    # any other caller.
    discord_user_id: int | None = None


class EveStructureTimerVerificationRequest(BaseModel):
    """Request model for structure timer API"""

    corporation_name: str
    alliance_name: str | None = None


class EveStructureTimerResponse(BaseModel):
    """Response model for structure timer API"""

    id: int
    name: str
    state: str
    type: str
    timer: datetime
    created_at: datetime
    updated_at: datetime | None = None
    created_by: int | None = None
    updated_by: int | None = None
    system_name: str
    corporation_name: str | None = None
    alliance_name: str | None = None
    structure_id: int | None = None
    campaign_id: int | None = None
    fitting: str | None = None
    # When the structure has repaired after the timer ends; the active board
    # keeps the timer until then.
    repair_ends: datetime


class CreatedTimerResponse(EveStructureTimerResponse):
    """POST /timers. With a task_id, ``task_linked`` says whether the task
    took the timer; it is saved either way."""

    task_linked: bool | None = None


class EveStructureTimerAlreadyReportedResponse(BaseModel):
    """409 from POST /timers: the timer is already on the board. `timer` is
    null when the caller may not see it (a campaign-only pilot whose
    campaign doesn't hold it)."""

    detail: str
    timer: EveStructureTimerResponse | None = None
    # Whether the caller's intel task took the timer; null without a task.
    task_linked: bool | None = None


@router.get(
    "", auth=AuthBearer(), response={200: List[StructureResponse], 403: None}
)
def get_structures(request):
    if not can_use_feature(request.user, "structures.view"):
        return 403, None
    structures = EveStructure.objects.filter(source=EveStructure.SOURCE_ESI)
    response = []
    for structure in structures:
        response.append(
            StructureResponse(
                id=structure.id,
                name=structure.name,
                type=structure.type_name,
                fuel_expires=structure.fuel_expires,
            )
        )
    return response


@router.get(
    "/timers",
    auth=AuthBearer(),
    response={200: List[EveStructureTimerResponse], 403: None},
)
def get_structure_timers(request, active: bool = True):
    if not can_use_feature(request.user, "structures.timers.view"):
        return 403, None

    now = timezone.now()
    timers = EveStructureTimer.objects.all()
    if active:
        # Timers still to come, and lapsed ones until the structure repairs.
        timers = timers.filter(timer__gte=now - LONGEST_REPAIR)

    response = []
    for timer in timers:
        item = _timer_response(timer)
        if active and item["repair_ends"] < now:
            continue
        response.append(item)

    return response


@router.post(
    "/timers",
    auth=AuthBearer(),
    description=(
        "If structure_name is not provided, selected_item_window will be "
        "parsed for values. A timer is already reported when a timer that "
        "hasn't passed has the same structure name and system and comes out "
        "within 15 minutes of it: the API adds nothing and answers 409 with "
        "that timer."
    ),
    response={
        200: CreatedTimerResponse,
        403: ErrorResponse,
        400: ErrorResponse,
        409: EveStructureTimerAlreadyReportedResponse,
    },
)
def create_structure_timer(request, payload: EveStructureTimerRequest):
    """
    Users paste something like
    Sosala - WATERMELLON
    0 m
    Reinforced until 2024.06.23 23:20:58

    Which is
    system_name - structure_name
    distance
    state until datetime

    Parse this and create an EveStructureTimer
    """
    user = _timer_author(request.user, payload)
    allowed, task = _timer_permission(user, payload)
    if not allowed:
        return 403, ErrorResponse(detail=_refusal(user))

    # Parse the request
    try:
        if payload.structure_name:
            structure_response = get_generic_details(
                payload.structure_name,
                payload.location,
                payload.timer,
            )
        elif is_orbital_paste(payload.selected_item_window):
            structure_response = get_skyhook_details(
                payload.selected_item_window
            )
        else:
            structure_response = get_structure_details(
                payload.selected_item_window
            )
    except ValueError as e:
        return 400, ErrorResponse.warn("Invalid request", str(e))

    # The Discord form leaves the owner optional; a skyhook's paste names it.
    if not (payload.corporation_name or "").strip():
        payload.corporation_name = structure_response.owner
    invalid = _timer_input_error(payload, structure_response)
    if invalid:
        return 400, ErrorResponse(detail=invalid)

    # Before the duplicate check, so a task only reaches its own system.
    if task and not _in_system(structure_response.location, task.system_name):
        return 403, ErrorResponse(
            detail=f"Your task only covers {task.system_name}."
        )

    existing = _already_reported_timer(structure_response)
    if existing:
        # The scout still found it, so it counts for their task.
        delivery = _deliver_timer(user, payload, structure_response, existing)
        visible = can_use_feature(user, "structures.timers.view") or (
            payload.campaign_id is not None
            and existing.campaign_id == payload.campaign_id
        )
        return 409, EveStructureTimerAlreadyReportedResponse(
            detail="Already reported",
            timer=_timer_response(existing) if visible else None,
            task_linked=(
                None if payload.task_id is None else delivery is not None
            ),
        )

    # Create the structure timer. A campaign that cannot take it (a system
    # name nobody knows) refuses the whole timer, so none is left unlinked.
    try:
        with transaction.atomic():
            timer = EveStructureTimer.objects.create(
                state=payload.state.value,
                type=payload.type.value,
                timer=structure_response.timer,
                created_by=user,
                corporation_name=payload.corporation_name,
                system_name=structure_response.location,
                name=structure_response.structure_name,
                campaign_id=payload.campaign_id,
                fitting=payload.fitting or None,
                selected_item_window=payload.selected_item_window or "",
            )
            if payload.campaign_id:
                _attach_timer_to_campaign(payload.campaign_id, timer, user)
    except ValueError as e:
        return 400, ErrorResponse(detail=str(e))

    logger.info("Timer %d submitted by %s", timer.id, user.username)
    delivery = _deliver_timer(user, payload, structure_response, timer)

    return {
        **_timer_response(timer),
        "task_linked": (
            None if payload.task_id is None else delivery is not None
        ),
    }


def _deliver_timer(user, payload, structure_response, timer):
    """Link a timer to the caller's intel task, labelled with their words."""
    return link_delivery(
        user,
        payload.task_id,
        timer=timer,
        label=delivery_label(
            structure_response.location,
            payload.type.value.replace("_", " ").title(),
            structure_response.structure_name,
        ),
    )


# Two reports of one structure's timer differ by how the pilot read or typed
# the time, so a timer this close to an existing one is the same timer.
DUPLICATE_TIMER_WINDOW = timedelta(minutes=15)


def _already_reported_timer(structure_response):
    """The timer on the board that this report duplicates, or None: same
    structure name and system (any case), not yet passed, and coming out
    within DUPLICATE_TIMER_WINDOW of the reported time. Best effort: two
    reports in the same instant can both get in, which is rare and harmless
    (the board already shows both), so there is no lock or constraint."""
    when = structure_response.timer
    if timezone.is_naive(when):
        when = timezone.make_aware(when, dt_timezone.utc)
    earliest = max(when - DUPLICATE_TIMER_WINDOW, timezone.now())
    return (
        EveStructureTimer.objects.filter(
            name__iexact=structure_response.structure_name or "",
            system_name__iexact=structure_response.location or "",
            timer__gte=earliest,
            timer__lte=when + DUPLICATE_TIMER_WINDOW,
        )
        .order_by("timer")
        .first()
    )


# A timer this far in the past is a typo (wrong year or day), not a live
# timer: the active board would hide it the moment it was added.
TIMER_PAST_GRACE = timedelta(hours=1)


def _system_names(location: str) -> list[str]:
    """The system names a location may mean. A skyhook's location is its
    planet ("I-MGAB VI"), so also try without a trailing planet numeral."""
    location = (location or "").strip()
    planet_system = re.sub(r"\s+[IVXLC]+$", "", location)
    return list(dict.fromkeys([location, planet_system or location]))


def _in_system(location: str, system_name: str) -> bool:
    return system_name.lower() in (
        name.lower() for name in _system_names(location)
    )


def _known_solar_system(location: str) -> bool:
    """Whether the location is in a real solar system (monitored, local or
    ESI)."""
    if not (location or "").strip():
        return False
    names = _system_names(location)
    monitored = Q()
    for name in names:
        monitored |= Q(name__iexact=name)
    if FeedMonitoredSystem.objects.filter(monitored).exists():
        return True
    for name in names:
        if solar_system_id(name) is not None:
            return True
    return False


def _timer_input_error(payload, structure_response) -> str | None:
    """Why a parsed timer can't go on the board, or None when it can."""
    if not (payload.corporation_name or "").strip():
        return "Enter the corporation that owns the structure."
    when = structure_response.timer
    if when is None:
        return "Enter when the timer comes out."
    if timezone.is_naive(when):
        # EVE time is UTC; pasted and typed timers carry no offset.
        when = timezone.make_aware(when, dt_timezone.utc)
    if when < timezone.now() - TIMER_PAST_GRACE:
        return (
            f"That timer ({when:%Y-%m-%d %H:%M} EVE) is in the past. "
            "Check the date and year."
        )
    location = (structure_response.location or "").strip()
    if not _known_solar_system(location):
        shown = location or "(none)"
        return f"That is an unknown solar system: {shown!r}."
    return None


def _timer_author(caller, payload):
    """Who the timer is from. The Discord bot (the holder of
    ``users.service_account``, never a superuser or staff fallback) submits
    /timer for a member named by ``discord_user_id``: that member, or None
    when their Discord account isn't linked to an active site user. Anyone
    else is themselves."""
    if payload.discord_user_id is None or not has_service_account_permission(
        caller
    ):
        return caller
    discord_user = (
        DiscordUser.objects.filter(id=payload.discord_user_id)
        .select_related("user")
        .first()
    )
    if discord_user is None:
        return None
    return discord_user.user


UNLINKED_DISCORD = (
    "Link your Discord account on my.minmatar.org first, "
    "then submit the timer again."
)


def _refusal(user) -> str:
    return UNLINKED_DISCORD if user is None else "Permission denied"


def _timer_permission(user, payload):
    """``(allowed, task)``: ``task`` is set when only a taken intel task lets
    them add the timer. A task never covers a timer on a campaign. Nobody
    may as an unlinked Discord user (``None``) or an inactive account."""
    if user is None or not user.is_active:
        return False, None
    if can_use_feature(
        user, "structures.timers.manage"
    ) or _campaign_timer_editor(user, payload.campaign_id):
        return True, None
    if payload.campaign_id:
        return False, None
    task = claimed_task(user, payload.task_id)
    return task is not None, task


def _campaign_timer_editor(user, campaign_id: int | None) -> bool:
    """Anyone taking part in the campaign adds a timer to it on the website,
    without the Alliance-wide timers feature (allied pilots)."""
    if not campaign_id:
        return False
    # pylint: disable=import-outside-toplevel
    from campaigns.models import Campaign
    from campaigns.services import disclosure

    campaign = Campaign.objects.filter(id=campaign_id).first()
    return campaign is not None and disclosure.may_add_timer(user, campaign)


def _attach_timer_to_campaign(campaign_id: int, timer, user) -> None:
    """Best-effort link so a bad campaign id does not fail timer create.

    Imported lazily: campaigns.endpoints.manage already imports this module's
    helpers, and loading campaigns.models at module import time would cycle.
    """
    # pylint: disable=import-outside-toplevel
    from campaigns.models import Campaign
    from campaigns.services import structures as structure_service

    campaign = Campaign.objects.filter(id=campaign_id).first()
    if campaign:
        structure_service.attach_timer(campaign, timer, created_by=user)


@router.post(
    "/timers/{timer_id}/verify",
    auth=AuthBearer(),
    response={
        200: EveStructureTimerResponse,
        403: ErrorResponse,
        400: ErrorResponse,
    },
)
def verify_structure_timer(
    request, timer_id: int, payload: EveStructureTimerVerificationRequest
):
    if not can_use_feature(request.user, "structures.timers.manage"):
        return 403, ErrorResponse(detail="Permission denied")

    try:
        timer = EveStructureTimer.objects.get(id=timer_id)
    except EveStructureTimer.DoesNotExist:
        return 400, ErrorResponse(detail="Timer does not exist")

    timer.updated_by = request.user
    timer.updated_at = datetime.now()
    timer.corporation_name = payload.corporation_name
    timer.alliance_name = payload.alliance_name
    timer.save()

    return _timer_response(timer)


CORRECT_FEATURE = "structures.timers.correct"


class EveStructureTimerPatch(BaseModel):
    """Fix a wrong timer: only the fields sent change."""

    name: str | None = None
    state: EveStructureState | None = None
    type: EveStructureType | None = None
    timer: datetime | None = None
    system_name: str | None = None
    corporation_name: str | None = None
    alliance_name: str | None = None
    fitting: str | None = None
    # Why, for the audit log; not stored on the timer.
    reason: str | None = None


class EveStructurePingResponse(BaseModel):
    """A structure ping the bot sent (or failed to send) to Discord"""

    id: int
    notification_type: str
    summary: str
    discord_success: bool
    structure_id: int | None = None
    created_at: datetime | None = None
    event_time: datetime | None = None


def _audit(user, summary: str) -> None:
    AuditEntry.objects.create(
        user=user, category="other", summary=summary[:255]
    )


def _timer_response(timer: EveStructureTimer) -> dict:
    return {
        "id": timer.id,
        "name": timer.name,
        "state": timer.state,
        "type": timer.type,
        "timer": timer.timer,
        "created_at": timer.created_at,
        "updated_at": timer.updated_at,
        "created_by": timer.created_by_id,
        "updated_by": timer.updated_by_id,
        "system_name": timer.system_name,
        "corporation_name": timer.corporation_name,
        "alliance_name": timer.alliance_name,
        "structure_id": timer.structure_id,
        "campaign_id": timer.campaign_id,
        "fitting": timer.fitting,
        "repair_ends": repair_ends(timer.type, timer.state, timer.timer),
    }


def _timer_label(timer: EveStructureTimer) -> str:
    return f"timer {timer.id} ({timer.system_name} - {timer.name})"


def _with_reason(summary: str, reason: str | None) -> str:
    reason = (reason or "").strip()
    return f"{summary}. Reason: {reason}" if reason else summary


@router.patch(
    "/timers/{timer_id}",
    auth=AuthBearer(),
    response={
        200: EveStructureTimerResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    summary="Correct a structure timer (recorded in the audit log)",
)
def update_structure_timer(
    request, timer_id: int, payload: EveStructureTimerPatch
):
    if not can_use_feature(request.user, CORRECT_FEATURE):
        return 403, ErrorResponse(detail="Permission denied")
    timer = EveStructureTimer.objects.filter(id=timer_id).first()
    if timer is None:
        return 404, ErrorResponse(detail="Timer does not exist")

    changes = payload.dict(exclude_unset=True)
    reason = changes.pop("reason", None)
    for field in ("name", "system_name"):
        if field in changes and not (changes[field] or "").strip():
            return 400, ErrorResponse(detail=f"{field} cannot be empty")
    if "timer" in changes and changes["timer"] is None:
        return 400, ErrorResponse(detail="timer cannot be empty")

    changed = []
    for field, value in changes.items():
        if isinstance(value, Enum):
            value = value.value
        if isinstance(value, str):
            value = value.strip()
        if field in ("alliance_name", "corporation_name", "fitting"):
            value = value or None
        if getattr(timer, field) != value:
            changed.append(f"{field} {getattr(timer, field)!r} -> {value!r}")
            setattr(timer, field, value)
    if changed:
        timer.updated_by = request.user
        timer.updated_at = datetime.now()
        timer.save()
        details = "; ".join(changed)
        _audit(
            request.user,
            _with_reason(
                f"Corrected {_timer_label(timer)}: {details}",
                reason,
            ),
        )
    return _timer_response(timer)


@router.delete(
    "/timers/{timer_id}",
    auth=AuthBearer(),
    response={204: None, 403: ErrorResponse, 404: ErrorResponse},
    summary="Delete a wrong structure timer (recorded in the audit log)",
)
def delete_structure_timer(request, timer_id: int, reason: str | None = None):
    if not can_use_feature(request.user, CORRECT_FEATURE):
        return 403, ErrorResponse(detail="Permission denied")
    timer = EveStructureTimer.objects.filter(id=timer_id).first()
    if timer is None:
        return 404, ErrorResponse(detail="Timer does not exist")
    label = _timer_label(timer)
    when = timer.timer
    timer.delete()
    _audit(
        request.user,
        _with_reason(
            f"Deleted {label}, was due {when:%Y-%m-%d %H:%M}", reason
        ),
    )
    return 204, None


@router.get(
    "/pings",
    auth=AuthBearer(),
    response={200: List[EveStructurePingResponse], 403: ErrorResponse},
    summary="Recent structure pings and whether Discord took them",
)
def get_structure_pings(
    request,
    failed_only: bool = False,
    notification_type: str | None = None,
    limit: int = 100,
):
    if not can_use_feature(request.user, CORRECT_FEATURE):
        return 403, ErrorResponse(detail="Permission denied")
    pings = EveStructurePing.objects.order_by("-created_at", "-id")
    if failed_only:
        pings = pings.filter(discord_success=False)
    if notification_type:
        pings = pings.filter(notification_type=notification_type)
    return [
        {
            "id": ping.id,
            "notification_type": ping.notification_type,
            "summary": ping.summary,
            "discord_success": ping.discord_success,
            "structure_id": ping.structure_id,
            "created_at": ping.created_at,
            "event_time": ping.event_time,
        }
        for ping in pings[: max(1, min(limit, 500))]
    ]


# Registered first so /locations/stagings is not read as a location id.
from .endpoints.get_stagings import (  # noqa: E402 pylint: disable=wrong-import-position
    router as stagings_router,
)

router.add_router("locations", stagings_router)

# Before the browser's own routes, for the same reason.
from .endpoints.tax_requests import (  # noqa: E402 pylint: disable=wrong-import-position
    router as tax_requests_router,
)

router.add_router("locations", tax_requests_router)

# Structure browser: alliance locations, submissions and their history.
from .location_router import (  # noqa: E402 pylint: disable=wrong-import-position
    router as location_router,
)

router.add_router("locations", location_router)
