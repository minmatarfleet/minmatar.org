"""Tell the API a scout pressed Take or Hand back on a fleet's scouting
post."""

import requests
from pydantic import BaseModel

from app.settings import settings

FLEETS_BASE_URL = f"{settings.API_URL}/fleets"
AUTH_HEADERS = {"Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"}


class ClaimReply(BaseModel):
    """What to answer the scout, privately."""

    message: str
    link_label: str | None = None
    link_url: str | None = None
    # They hold the request: the answer gets a Hand back button.
    held: bool = False


def claim(request_id: int, discord_user_id: int, *, take: bool) -> ClaimReply:
    response = requests.post(
        f"{FLEETS_BASE_URL}/scouting/{request_id}/discord-claim",
        headers=AUTH_HEADERS,
        json={"discord_user_id": discord_user_id, "take": take},
        timeout=10,
    )
    response.raise_for_status()
    return ClaimReply.model_validate(response.json())
