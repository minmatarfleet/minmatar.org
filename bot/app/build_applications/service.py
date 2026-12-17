"""Tell the API an applicant confirmed the BUILD steps the game doesn't share."""

import requests
from pydantic import BaseModel

from app.settings import settings

HELP_TICKETS_BASE_URL = f"{settings.API_URL}/help-tickets"
AUTH_HEADERS = {"Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"}


class BuildConfirmRequest(BaseModel):
    discord_user_id: int


class ConfirmError(Exception):
    pass


def confirm_build_application(application_id: int, discord_user_id: int) -> None:
    response = requests.post(
        f"{HELP_TICKETS_BASE_URL}/build-applications/{application_id}/discord-confirm",
        headers=AUTH_HEADERS,
        json=BuildConfirmRequest(discord_user_id=discord_user_id).model_dump(),
        timeout=10,
    )
    if response.status_code >= 400:
        detail = "Request failed"
        try:
            detail = response.json().get("detail") or detail
        except Exception:
            detail = response.text or detail
        raise ConfirmError(str(detail))
