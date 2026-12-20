"""The timerboard message of a registered channel (issue #3556).

A channel keeps one message however many campaigns are registered on it.
"""

from __future__ import annotations

from campaigns.services import disclosure, discord_posts
from campaigns.services.discord_link_access import link_is_active
from discord.forwarding import registry
from discord.forwarding.matching import Owner, RUNNING

# Discord allows five buttons in a row.
MAX_BUTTONS = 5


def _campaign(row):
    if row.campaign_link_id:
        return row.campaign_link.campaign
    return row.campaign


def timerboard_payload(rules: list) -> dict:
    campaigns = sorted(
        {c for c in map(_campaign, rules) if c}, key=lambda c: c.pk
    )
    payloads = [discord_posts.timerboard(c) for c in campaigns]
    if len(payloads) == 1:
        return payloads[0]
    # One message: each campaign gets an equal share of it.
    share = discord_posts.DISCORD_MESSAGE_LIMIT // len(payloads) - 2
    parts = []
    for payload in payloads:
        head, *lines = payload["content"].splitlines(keepends=True)
        parts.append(discord_posts.clip(lines, head, limit=share))
    buttons = []
    for campaign, payload in zip(campaigns, payloads):
        button = dict(payload["components"][0]["components"][0])
        button["label"] = f"Timers · {campaign.name}"[:80]
        buttons.append(button)
    return {
        "content": "\n\n".join(parts),
        "allowed_mentions": discord_posts.NO_MENTIONS,
        "components": [{"type": 1, "components": buttons[:MAX_BUTTONS]}],
    }


def timerboard_standing(row) -> str:
    """Whether the rule's timerboard is kept up, frozen or removed."""
    campaign = _campaign(row)
    if campaign is None:
        return registry.REVOKED
    if campaign.status not in discord_posts.POSTING_STATUSES:
        return registry.FROZEN
    # A draft campaign posts to its coordination server only.
    if (
        row.owner != Owner.CAMPAIGN_COORDINATION
        and campaign.status not in RUNNING
    ):
        return registry.REVOKED
    if row.owner == Owner.CAMPAIGN_ALLY and (
        not disclosure.coordinator_may(campaign, "timers")
        or not link_is_active(row.campaign_link)
    ):
        return registry.REVOKED
    return registry.LIVE
