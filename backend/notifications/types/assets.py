"""Asking a pilot about ships or items nobody uses (docs/idle-assets.md).

The messages never say where a ship is: a Discord message can be seen over a
shoulder, and the pilot knows.
"""

from __future__ import annotations

from app.links import site_url
from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

SHIP_ASK_KEY = "assets.ship_ask"
ITEM_ASK_KEY = "assets.item_ask"
EXPORT_OFFER_KEY = "assets.export_offer"
ASSETS_PATH = "/assets/"


def _render(title: str, ctx: dict) -> dict:
    lines = [f"“{ctx['note']}”"] if ctx["note"] else []
    body = "\n".join([*lines, ctx["asked_by"]])
    url = site_url(ASSETS_PATH)
    return {
        "title": title,
        "body": body,
        "url": url,
        "discord_embed": {
            "title": title,
            "url": url,
            "description": body,
            "color": 0xB7321E,
        },
        "ask_id": ctx["ask_id"],
    }


def render_ship_ask(ctx: dict) -> dict:
    return {
        **_render(f"Can you bring your {ctx['what']} to staging?", ctx),
        # Selling starts on the page: an answer alone sells nothing.
        "discord_link": {
            "label": "I'll sell it",
            "url": site_url(ASSETS_PATH),
        },
    }


def render_item_ask(ctx: dict) -> dict:
    return _render(f"Can you sell us {ctx['what']}?", ctx)


def _answer(delivery, says_yes: bool) -> str:
    # pylint: disable=import-outside-toplevel
    from idle_assets.helpers.asks import answer_from_discord

    return answer_from_discord(
        delivery.user, delivery.payload.get("ask_id"), says_yes
    )


def _type(key, label, description, render, labels) -> NotificationType:
    return register(
        NotificationType(
            key=key,
            feature="assets",
            label=label,
            description=description,
            channels=(NotificationChannel.DISCORD,),
            defaults={NotificationChannel.DISCORD: True},
            render=render,
            ask_yes_no=True,
            yes_no_labels=labels,
            on_answer=_answer,
            # Hidden for now: nobody else should read about it.
            needs_feature="idle_assets.view",
        )
    )


SHIP_ASK = _type(
    SHIP_ASK_KEY,
    "Bring a ship to staging",
    "A Discord DM when someone asks you to bring a ship you don't fly.",
    render_ship_ask,
    ("I'll move it", "Keep it there"),
)
ITEM_ASK = _type(
    ITEM_ASK_KEY,
    "Sell items our orders need",
    "A Discord DM when someone asks for items our fitting orders need.",
    render_item_ask,
    ("I'll sell them", "Keep them"),
)


def render_export_offer(ctx: dict) -> dict:
    ships = "1 ship" if ctx["ships"] == 1 else f"{ctx['ships']} ships"
    title = f"{ctx['isk']} for {ships}"
    body = (
        "You haven't flown them in 90 days.\n"
        f"{ctx['buyer']} buys at {ctx['percent']}% of Jita, "
        f"until {ctx['until']}."
    )
    url = site_url(ASSETS_PATH)
    return {
        "title": title,
        "body": body,
        "url": url,
        "discord_embed": {
            "title": title,
            "url": url,
            "description": body,
            "color": 0xB7321E,
        },
        "discord_link": {"label": "See the offer", "url": url},
    }


EXPORT_OFFER = register(
    NotificationType(
        key=EXPORT_OFFER_KEY,
        feature="assets",
        label="An offer for your ships",
        description=(
            "A Discord DM when a freighter pilot offers to buy ships you "
            "don't fly."
        ),
        channels=(NotificationChannel.DISCORD,),
        defaults={NotificationChannel.DISCORD: True},
        render=render_export_offer,
        needs_feature="idle_assets.view",
    )
)
