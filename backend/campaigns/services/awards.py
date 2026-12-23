"""The three awards at the end of a campaign.

The weekly ones are alliance-wide now (achievements.helpers.weekly). Rows with
scope "week" are the awards campaigns gave out before that.
"""

from __future__ import annotations

from campaigns.constants import CAMPAIGN_AWARDS
from campaigns.models import Campaign, CampaignAward, CampaignParticipantStat


def close_campaign(campaign: Campaign) -> int:
    """The three awards that can only be decided once it is over."""
    stats = CampaignParticipantStat.objects.filter(campaign=campaign)
    if not stats.exists():
        return 0

    awarded = 0
    for code, label, metric in CAMPAIGN_AWARDS:
        winner = _winner(campaign, stats, metric)
        if winner is None:
            continue
        user_id, value = winner

        _, created = CampaignAward.objects.get_or_create(
            campaign=campaign,
            code=code,
            week_start=None,
            defaults={
                "user_id": user_id,
                "label": label,
                "scope": "campaign",
                "payload": {"metric": metric, "value": value},
            },
        )
        if created:
            awarded += 1

    return awarded


def _winner(campaign: Campaign, stats, metric: str) -> tuple[int, int] | None:
    """``(user_id, value)`` of the pilot with the most, or None on zero."""
    if metric == "days_fought":
        most = _most_days_fought(campaign)
        if most:
            return most
        # Nobody fought (a plexing campaign): the days they were active.
        metric = "active_days"
    best = stats.order_by(f"-{metric}").first()
    value = getattr(best, metric, 0)
    return (best.user_id, value) if value else None


def _most_days_fought(campaign: Campaign) -> tuple[int, int] | None:
    """The same days the campaign's stamps are ranked on, so Ever Present is
    the pilot shown first there."""
    # achievements reads campaigns, so import it late.
    # pylint: disable-next=import-outside-toplevel
    from achievements.helpers.deployments import most_days_fought

    return most_days_fought(campaign)
