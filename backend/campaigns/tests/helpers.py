"""Shared fixtures for campaign tests."""

from __future__ import annotations

from datetime import timedelta

import factory
from django.contrib.auth.models import Group, Permission, User
from django.db.models import signals
from django.utils import timezone

from campaigns.helpers import TAKE_PART_FEATURE
from campaigns.models import (
    Campaign,
    CampaignCoordinator,
    CampaignDiscordLink,
    CampaignStatus,
    CampaignSystem,
    SystemGoal,
    SystemRole,
)
from campaigns.services.forwarding_rules import (
    set_campaign_channels,
    set_link_channels,
)
from eveonline.models import EveCharacter
from feed.models import FeedKillmail
from groups.features.registry import FEATURE_DEFINITIONS
from groups.helpers.feature_access import clear_feature_cache
from groups.models import AffiliationType, PilotFeature, UserAffiliation

# Re-exported: campaign tests import auth_headers from here.
from app.testing import auth_headers  # pylint: disable=unused-import

KAMELA = 30003069
KOURMONEN = 30003068


def make_link(channels=None, **fields) -> CampaignDiscordLink:
    """A linked server, and the channels picked on it by slot."""
    link = CampaignDiscordLink.objects.create(**fields)
    set_link_channels(link, channels or {})
    return link


def make_campaign(channels=None, **overrides) -> Campaign:
    now = timezone.now()
    defaults = {
        "slug": "test-push",
        "short_code": "TST",
        "name": "Test Push",
        "status": CampaignStatus.ACTIVE,
        "start_at": now - timedelta(days=7),
        "end_at": now + timedelta(days=7),
    }
    defaults.update(overrides)
    campaign = Campaign.objects.create(**defaults)
    set_campaign_channels(campaign, channels or {})
    CampaignSystem.objects.create(
        campaign=campaign,
        solar_system_id=KAMELA,
        name="Kamela",
        goal=SystemGoal.TAKE,
        role=SystemRole.PRIMARY,
    )
    return campaign


def join_alliance(user: User) -> None:
    """Put a user in the affiliation whose activity campaigns count."""
    definition = FEATURE_DEFINITIONS[TAKE_PART_FEATURE]
    # Muted: saving these also syncs Discord roles.
    with factory.django.mute_signals(signals.pre_save, signals.post_save):
        group, _ = Group.objects.get_or_create(name="Campaign pilots")
        affiliation, _ = AffiliationType.objects.get_or_create(
            group=group, defaults={"priority": 901}
        )
        feature, _ = PilotFeature.objects.get_or_create(
            code=TAKE_PART_FEATURE,
            defaults={
                "label": definition.label,
                "scope": definition.scope,
                "legacy_permission": definition.legacy_permission,
            },
        )
        feature.affiliations.add(affiliation)
        UserAffiliation.objects.get_or_create(
            user=user, affiliation=affiliation
        )
    clear_feature_cache()


def leave_alliance(user: User) -> None:
    with factory.django.mute_signals(signals.pre_delete, signals.post_delete):
        # A queryset's delete: the model's own also syncs community groups.
        UserAffiliation.objects.filter(user=user).delete()


def make_pilot(username: str, character_id: int):
    """An Alliance pilot with one character: campaigns count them."""
    user = User.objects.create(username=username)
    character = EveCharacter.objects.create(
        character_id=character_id,
        character_name=username.title(),
        user=user,
    )
    join_alliance(user)
    return user, character


def make_coordinator(campaign: Campaign, user: User) -> None:
    """Invite the user to run the campaign, in the Alliance or not."""
    character = EveCharacter.objects.filter(user=user).first()
    if character is None:
        character = EveCharacter.objects.create(
            character_id=9_500_000 + user.id,
            character_name=f"Coordinator {user.id}",
            user=user,
        )
    CampaignCoordinator.objects.create(
        campaign=campaign,
        character_id=character.character_id,
        character_name=character.character_name,
    )


def make_feed_killmail(
    killmail_id: int,
    *,
    solar_system_id: int = KAMELA,
    victim_character_id: int | None = None,
    attacker_ids: list[int] | None = None,
    killmail_time=None,
    isk_value: int = 50_000_000,
    ship_type_id: int = 587,
):
    """A FeedKillmail shaped like the real zKill payload."""
    killmail_time = killmail_time or timezone.now()
    attackers = [
        {
            "character_id": character_id,
            "corporation_id": 98000001,
            "ship_type_id": 621,
            "damage_done": 1000,
            "final_blow": index == 0,
        }
        for index, character_id in enumerate(attacker_ids or [])
    ]

    return FeedKillmail.objects.create(
        killmail_id=killmail_id,
        hash="abc123",
        killmail_time=killmail_time,
        solar_system_id=solar_system_id,
        victim_character_id=victim_character_id,
        victim_ship_type_id=ship_type_id,
        attacker_summary=attackers,
        raw_killmail={
            "killmail_id": killmail_id,
            "killmail_time": killmail_time.isoformat(),
            "solar_system_id": solar_system_id,
            "victim": {
                "character_id": victim_character_id,
                "corporation_id": 98000002,
                "ship_type_id": ship_type_id,
            },
            "attackers": attackers,
        },
        zkb_meta={"totalValue": isk_value, "solo": len(attackers) == 1},
    )


def grant(user: User, *codenames: str) -> None:
    """Give a user the legacy permissions a campaign feature falls back to."""
    for codename in codenames:
        permission = Permission.objects.filter(
            content_type__app_label="campaigns", codename=codename
        ).first()
        if permission:
            user.user_permissions.add(permission)
    user.refresh_from_db()
