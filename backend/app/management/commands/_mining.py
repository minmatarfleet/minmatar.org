"""The e2e Mining group: two months of ore, so the Activity tab has a month
to show (docs/tribes/mining-leaderboard.md)."""

from datetime import timedelta

from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from eveonline.models.characters import EveCharacterMiningEntry
from eveonline.helpers.characters import user_primary_character
from tribes.helpers.mining_month import (
    MINING_GROUP_CODE,
    previous_month,
    refresh_mining_month,
)
from tribes.models import (
    Tribe,
    TribeGroup,
    TribeGroupMembership,
    TribeGroupMembershipCharacter,
)

MINING_TRIBE_ID = 970
MINING_GROUP_ID = 971


def seed_mining(chief, miners):
    """`chief` leads the tribe; each of `miners` is an active member who
    mined this month and last."""
    tribe, _ = Tribe.objects.get_or_create(
        slug="supply", defaults={"id": MINING_TRIBE_ID, "name": "Supply"}
    )
    tribe.chief = chief
    tribe.save(update_fields=["chief"])
    group, _ = TribeGroup.objects.get_or_create(
        code=MINING_GROUP_CODE,
        defaults={"id": MINING_GROUP_ID, "tribe": tribe, "name": "Mining"},
    )
    category, _ = EveCategory.objects.get_or_create(
        id=25, defaults={"name": "Asteroid", "published": True}
    )
    ore_group, _ = EveGroup.objects.get_or_create(
        id=462,
        defaults={
            "name": "Veldspar",
            "published": True,
            "eve_category": category,
        },
    )
    ore, _ = EveType.objects.get_or_create(
        id=1230,
        defaults={
            "name": "Veldspar",
            "volume": 0.1,
            "eve_group": ore_group,
            "published": True,
        },
    )
    today = timezone.now().date()
    current = today.replace(day=1)
    last = previous_month(current)
    for index, user in enumerate(miners, start=1):
        membership, _ = TribeGroupMembership.objects.get_or_create(
            tribe_group=group,
            user=user,
            defaults={"status": TribeGroupMembership.STATUS_ACTIVE},
        )
        character = user_primary_character(user)
        if not character:
            continue
        TribeGroupMembershipCharacter.objects.get_or_create(
            membership=membership, character=character
        )
        for day in (last + timedelta(days=2), today):
            EveCharacterMiningEntry.objects.create(
                character=character,
                eve_type=ore,
                date=day,
                quantity=10_000_000 * index,
                solar_system_id=30002053,
            )
    for month in (current, last):
        refresh_mining_month(group, month)
