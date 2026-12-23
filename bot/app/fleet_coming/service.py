"""Tell the API a pilot pressed I'm coming on a fleet's ping."""

import requests
from pydantic import BaseModel

from app.settings import settings

FLEETS_BASE_URL = f"{settings.API_URL}/fleets"
AUTH_HEADERS = {"Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"}


class ComingReply(BaseModel):
    """What to answer the pilot, privately."""

    message: str
    link_label: str | None = None
    link_url: str | None = None


def sign_up(fleet_id: int, discord_user_id: int) -> ComingReply:
    response = requests.post(
        f"{FLEETS_BASE_URL}/{fleet_id}/discord-coming",
        headers=AUTH_HEADERS,
        json={"discord_user_id": discord_user_id},
        timeout=10,
    )
    if response.status_code == 404:
        return ComingReply(message="This fleet was deleted.")
    response.raise_for_status()
    return ComingReply.model_validate(response.json())
