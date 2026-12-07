"""Test fixture: let users create fitting buy orders.

Only alliance and associate members may (``market.fitting_buy_orders.create``,
owner decision 2026-12-07), so tests that create orders make their users
alliance members.
"""

import io

import factory
from django.contrib.auth.models import Group
from django.db.models import signals

from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncCommand,
)
from groups.models import AffiliationType, UserAffiliation

PRIORITIES = {"Alliance": 40, "Associate": 30, "Militia": 20, "Guest": 10}


def affiliation(name: str) -> AffiliationType:
    with factory.django.mute_signals(signals.post_save, signals.m2m_changed):
        group, _ = Group.objects.get_or_create(name=f"{name} Group")
        found, _ = AffiliationType.objects.get_or_create(
            name=name,
            defaults={
                "group": group,
                "priority": PRIORITIES[name],
                "default": False,
            },
        )
    return found


def grant_fitting_buy_orders(*users, name: str = "Alliance") -> None:
    """Make each user a member of ``name`` and wire the features."""
    wired = affiliation(name)
    clear_feature_cache()
    SyncCommand(stdout=io.StringIO(), stderr=io.StringIO()).handle()
    with factory.django.mute_signals(signals.post_save, signals.m2m_changed):
        for user in users:
            UserAffiliation.objects.update_or_create(
                user=user, defaults={"affiliation": wired}
            )
    clear_feature_cache()
