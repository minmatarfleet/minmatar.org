"""Tell the API which button the LP team pressed on a buyer's help ticket."""

import requests

from app.settings import settings

PURCHASES_URL = f"{settings.API_URL}/industry/loyalty/purchases"
AUTH_HEADERS = {"Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"}


class LpPurchaseActionError(Exception):
    """The API refused; the message is for the person who pressed."""


def post_action(purchase_id: int, discord_user_id: int, action: str) -> None:
    response = requests.post(
        f"{PURCHASES_URL}/{purchase_id}/discord-action",
        headers=AUTH_HEADERS,
        json={"discord_user_id": discord_user_id, "action": action},
        timeout=10,
    )
    if response.status_code in (403, 404, 409):
        raise LpPurchaseActionError(response.json()["detail"])
    response.raise_for_status()
