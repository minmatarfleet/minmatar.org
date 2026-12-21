from datetime import datetime
from enum import Enum

import requests
from pydantic import BaseModel

from app.settings import settings

API_URL = settings.API_URL
TIMERS_URL = f"{API_URL}/structures/timers"


class EveStructureState(Enum):
    ANCHORING = "anchoring"
    ARMOR = "armor"
    HULL = "hull"
    UNANCHORING = "unanchoring"


class EveStructureType(Enum):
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


class EveStructureTimerResponse(BaseModel):
    id: int
    name: str
    state: str
    type: str
    timer: datetime
    created_at: datetime
    updated_at: datetime
    created_by: int
    updated_by: int | None = None
    system_name: str
    corporation_name: str | None = None
    alliance_name: str | None = None
    structure_id: int | None = None


class EveStructureTimerRequest(BaseModel):
    selected_item_window: str
    corporation_name: str
    state: EveStructureState
    type: EveStructureType
    # The member who ran /timer: the API checks their rights, not the bot's.
    discord_user_id: int | None = None


def get_timers():
    """
    Get timers for the bot response
    """
    response = requests.get(
        TIMERS_URL,
        headers={"Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"},
        timeout=5,
    )
    response.raise_for_status()
    return [EveStructureTimerResponse(**timer) for timer in response.json()]


class TimerAlreadyReported(Exception):
    """The API found the timer already on the board (409) and added none."""


class TimerRefused(Exception):
    """The API refused the member (403); the message says why."""


def submit_timer(timer: EveStructureTimerRequest):
    """
    Create a timer. Raises TimerAlreadyReported when it is a duplicate.
    """
    body = {
        "state": timer.state.value,
        "type": timer.type.value,
        "selected_item_window": timer.selected_item_window,
        "corporation_name": timer.corporation_name,
        "discord_user_id": timer.discord_user_id,
    }
    response = requests.post(
        TIMERS_URL,
        headers={"Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"},
        json=body,
        timeout=5,
    )
    if response.status_code == 409:
        raise TimerAlreadyReported()
    if response.status_code == 403:
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        raise TimerRefused(detail or "You can't add timers.")
    response.raise_for_status()
    return response.json()
