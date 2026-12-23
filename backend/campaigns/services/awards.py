"""The three awards at the end of a campaign.

The weekly ones are alliance-wide now (achievements.helpers.weekly). Rows with
scope "week" are the awards campaigns gave out before that.
"""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from campaigns.constants import CAMPAIGN_AWARDS
from campaigns.models import (
    Campaign,
    CampaignAward,
    CampaignParticipantStat,
    CampaignStatus,
)

EVER_PRESENT = "ever_present"


# Late killmails are in by now, as for the weekly tops.
EVER_PRESENT_DELAY = timedelta(hours=24)
# Stop looking at a campaign nobody took part in.
EVER_PRESENT_WINDOW = timedelta(days=30)


def close_campaign(campaign: Campaign) -> int:
    """The awards decided as it ends. Ever Present waits for late killmails
    (``award_ever_present``)."""
    return sum(
        _give(campaign, code, label, metric, _best_stat(campaign, metric))
        for code, label, metric in CAMPAIGN_AWARDS
        if code != EVER_PRESENT
    )


def award_ever_present() -> int:
    """Ever Present, a day after each campaign ends. Runs with every stamp
    refresh, so one that failed is tried again."""
    now = timezone.now()
    label, metric = next(
        (label, metric)
        for code, label, metric in CAMPAIGN_AWARDS
        if code == EVER_PRESENT
    )
    ended = Campaign.objects.filter(
        status=CampaignStatus.COMPLETED,
        end_at__lte=now - EVER_PRESENT_DELAY,
        end_at__gt=now - EVER_PRESENT_WINDOW,
    ).exclude(
        id__in=CampaignAward.objects.filter(code=EVER_PRESENT).values(
            "campaign_id"
        )
    )
    awarded = 0
    for campaign in ended:
        # Nobody fought (a plexing campaign): the days they were active.
        winner = _most_days_fought(campaign) or _best_stat(
            campaign, "active_days"
        )
        awarded += _give(campaign, EVER_PRESENT, label, metric, winner)
    return awarded


def _give(campaign, code, label, metric, winner) -> int:
    if winner is None:
        return 0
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
    return int(created)


def _best_stat(campaign: Campaign, metric: str) -> tuple[int, int] | None:
    """``(user_id, value)`` of the pilot with the most, or None on zero."""
    best = (
        CampaignParticipantStat.objects.filter(campaign=campaign)
        .order_by(f"-{metric}")
        .first()
    )
    value = getattr(best, metric, 0)
    return (best.user_id, value) if value else None


def _most_days_fought(campaign: Campaign) -> tuple[int, int] | None:
    """The same days the campaign's stamps are ranked on, so Ever Present is
    the pilot shown first there."""
    # achievements reads campaigns, so import it late.
    # pylint: disable-next=import-outside-toplevel
    from achievements.helpers.deployments import most_days_fought

    return most_days_fought(campaign)
