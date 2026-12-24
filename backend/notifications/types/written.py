"""For types whose text is written where the thing happens: the context holds
``title``, ``body``, ``url`` and ``button``."""

from __future__ import annotations

from notifications.discord_buttons import link_button_components


def render_written(ctx: dict) -> dict:
    return {
        "title": ctx["title"],
        "body": ctx["body"].replace("**", ""),
        "url": ctx["url"],
        "discord_message": ctx["body"],
        "discord_components": link_button_components(
            ctx["button"], ctx["url"]
        ),
    }
