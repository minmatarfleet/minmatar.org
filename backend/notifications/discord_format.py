"""Feature branding for Discord notification embeds."""

from __future__ import annotations

import re

# Human labels for notification `feature` keys (registry field).
FEATURE_LABELS: dict[str, str] = {
    "industry": "Industry",
    "fleets": "Fleets",
    "tribes": "Tribes",
    "learning": "Mentors",
    "corporations": "Corporations",
    "community": "Community",
    "tasks": "Tasks",
    "campaigns": "Campaigns",
    "agent": "Alliance assistant",
    "recruitment": "Recruitment",
    "freight": "Freight",
    "jumps": "Jump planner",
    "assets": "Assets",
    "market": "Market",
}

# Discord embed accent colors (decimal).
FEATURE_COLORS: dict[str, int] = {
    "industry": 0xC45C26,  # Minmatar-ish orange
    "fleets": 0xB91C1C,  # fleet red
    "tribes": 0x2B6CB0,  # alliance blue
    "learning": 0xF1D9A0,  # fleet yellow
    "corporations": 0x2B6CB0,  # alliance blue
    "community": 0x2B6CB0,  # alliance blue
    "tasks": 0xB91C1C,  # fleet red
    "campaigns": 0xB91C1C,  # fleet red
    "agent": 0x2B6CB0,  # alliance blue
    "recruitment": 0xF1D9A0,  # fleet yellow
    "freight": 0xC45C26,  # Minmatar-ish orange
    "jumps": 0xB91C1C,  # fleet red
    "assets": 0xB91C1C,  # fleet red
    "market": 0xC45C26,  # Minmatar-ish orange
}

_DEFAULT_COLOR = 0x4A5568


def feature_label(feature: str | None) -> str:
    if not feature:
        return "Notification"
    return FEATURE_LABELS.get(feature, feature.replace("_", " ").title())


def feature_color(feature: str | None) -> int:
    if not feature:
        return _DEFAULT_COLOR
    return FEATURE_COLORS.get(feature, _DEFAULT_COLOR)


def escape_markdown(text: str) -> str:
    """Text a pilot wrote, shown as they typed it: no masked links, no
    styling."""
    return re.sub(r"([\\\[\]()*_~`>|#])", r"\\\1", text)


def discord_embed_from_payload(payload: dict) -> dict:
    """
    Build a Discord embed that shows which product area the ping is from.

    Uses `feature` / `feature_label` on the payload (set by the notify service)
    plus the existing title / discord_message / url fields.
    """
    label = payload.get("feature_label") or feature_label(
        payload.get("feature")
    )
    description = (
        payload.get("discord_message") or payload.get("body") or ""
    ).strip()
    embed: dict = {
        "author": {"name": label},
        "color": feature_color(payload.get("feature")),
    }
    if description:
        embed["description"] = description

    title = (payload.get("title") or "").strip()
    # Avoid repeating the same heading when discord_message already leads with it.
    if title and not _description_starts_with_title(description, title):
        embed["title"] = title

    # Discord only hyperlinks embed.url when title is set.
    url = (payload.get("url") or "").strip()
    if url and embed.get("title"):
        embed["url"] = url

    return embed


def _description_starts_with_title(description: str, title: str) -> bool:
    if not description or not title:
        return False
    first_line = description.lstrip().split("\n", 1)[0]
    # Strip markdown heading / bold markers and backticks for a loose match.
    normalized = (
        first_line.replace("#", "")
        .replace("`", "")
        .replace("*", "")
        .strip()
        .lower()
    )
    return normalized == title.lower() or normalized.startswith(title.lower())
