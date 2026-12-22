import logging
import random

import requests
from django.conf import settings

from app.celery import app
from discord.client import DiscordClient
from industry.order_summary import has_active_orders
from reminders.industry_daily_summary import (
    build_industry_daily_summary_message,
)
from reminders.messages.rat_quotes import rat_quotes

logger = logging.getLogger(__name__)


@app.task
def get_rat_quote():
    # Only our own server: the Rat Cave webhook was retired in December 2026.
    webhook_urls = [
        url
        for url in [settings.DISCORD_HOLY_RAT_WEBHOOK_MINMATAR_FLEET]
        if url
    ]
    # message is in format "book - quote"
    message = random.choice(rat_quotes)
    message = message.split("-")
    message = f"> {message[1]}\n> {message[0]}"

    for webhook_url in webhook_urls:
        requests.post(
            webhook_url,
            json={"content": message},
            timeout=5,
        )


@app.task
def send_industry_daily_summary():
    """Post industry order overview to the industry Discord channel (daily beat)."""
    channel_id = getattr(settings, "DISCORD_INDUSTRY_CHANNEL_ID", None)
    if not channel_id:
        logger.info(
            "DISCORD_INDUSTRY_CHANNEL_ID unset or 0; skipping industry summary"
        )
        return
    if not has_active_orders():
        # No active orders means no unassigned items either: nothing to say.
        logger.info("No active industry orders; skipping industry summary")
        return
    message = build_industry_daily_summary_message()
    try:
        DiscordClient().create_message(channel_id, message)
    except Exception as exc:  # pylint: disable=broad-except
        logger.error(
            "Failed to post industry daily summary to Discord channel %s: %s",
            channel_id,
            exc,
        )
