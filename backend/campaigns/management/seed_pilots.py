"""Who the dev seeds count: the pilots who fought in a campaign's systems."""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from campaigns.helpers import TAKE_PART_FEATURE
from campaigns.models import Campaign
from eveonline.models import EveCharacter
from feed.models import FeedKillmail
from groups.models import AffiliationType, UserAffiliation


def seed_pilots(campaign: Campaign, limit: int, days: int) -> list[int]:
    """Put up to ``limit`` pilots seen in the campaign's systems in an
    affiliation whose activity counts. Returns their user ids."""
    affiliation = AffiliationType.objects.filter(
        pilotfeature__code=TAKE_PART_FEATURE
    ).first()
    if affiliation is None:
        return []
    character_ids: set[int] = set()
    for attackers, victim_id in FeedKillmail.objects.filter(
        solar_system_id__in=campaign.system_ids(),
        killmail_time__gte=timezone.now() - timedelta(days=days),
    ).values_list("attacker_summary", "victim_character_id"):
        character_ids.add(victim_id)
        character_ids.update(a.get("character_id") for a in attackers or [])
    owners = EveCharacter.objects.filter(
        character_id__in=character_ids - {None}, user__isnull=False
    ).values("user_id")
    user_ids = list(
        User.objects.filter(id__in=owners)
        .order_by("id")
        .values_list("id", flat=True)[:limit]
    )
    already = set(
        UserAffiliation.objects.filter(user_id__in=user_ids).values_list(
            "user_id", flat=True
        )
    )
    for user_id in user_ids:
        if user_id not in already:
            UserAffiliation.objects.create(
                user_id=user_id, affiliation=affiliation
            )
    return user_ids
