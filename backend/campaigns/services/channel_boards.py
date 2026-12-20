"""The timerboard message of a registered channel (issue #3556).

A channel keeps one message however many campaigns are registered on it. An
alliance rule that names no campaign gets every timer.
"""

from __future__ import annotations

from django.utils import timezone

from app.links import site_url
from campaigns.services import disclosure, discord_posts
from campaigns.services.discord_link_access import link_is_active
from discord.forwarding import registry
from discord.forwarding.matching import CAMPAIGN_OWNERS, Owner, RUNNING

# Discord allows five buttons in a row.
MAX_BUTTONS = 5


def _campaign(row):
    if row.campaign_link_id:
        return row.campaign_link.campaign
    return row.campaign


def _alliance_timerboard() -> dict:
    """Every upcoming timer. Only what the timer itself holds: a campaign's
    name and its notes on a structure may not be for the whole alliance."""
    # Imported here: structures imports campaigns at load time.
    from structures.models import EveStructureTimer  # pylint: disable=C0415

    timers = EveStructureTimer.objects.filter(
        timer__gt=timezone.now()
    ).order_by("timer", "id")
    return discord_posts.timers_message(
        "## Alliance · Timers\n",
        [
            discord_posts.timer_line(timer, owner=timer.alliance_name)
            for timer in timers
        ],
        site_url("/intel/timers/active/"),
    )


def timerboard_payload(rules: list) -> dict:
    if any(_campaign(rule) is None for rule in rules):
        # Every campaign's timers are on it too.
        return _alliance_timerboard()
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
        if row.owner == Owner.ALLIANCE:
            return registry.LIVE
        return registry.REVOKED
    if campaign.status not in discord_posts.POSTING_STATUSES:
        return registry.FROZEN
    if campaign.undisclosed and row.owner not in CAMPAIGN_OWNERS:
        # Only its managers and coordinators may know of it.
        return registry.REVOKED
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
