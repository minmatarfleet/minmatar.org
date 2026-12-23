"""Tell the API which button staff pressed on an Associates help ticket."""

import requests

from app.settings import settings

ASSOCIATES_BASE_URL = f"{settings.API_URL}/applications/associates"
AUTH_HEADERS = {"Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"}


class AssociateActionError(Exception):
    """The API refused; the message is for the person who pressed."""


def post_action(
    request_id: int,
    discord_user_id: int,
    action: str,
    reason: str | None = None,
    note: str = "",
) -> None:
    response = requests.post(
        f"{ASSOCIATES_BASE_URL}/requests/{request_id}/discord-action",
        headers=AUTH_HEADERS,
        json={
            "discord_user_id": discord_user_id,
            "action": action,
            "reason": reason,
            "note": note,
        },
        timeout=10,
    )
    if response.status_code in (403, 404, 409):
        raise AssociateActionError(response.json()["detail"])
    response.raise_for_status()
