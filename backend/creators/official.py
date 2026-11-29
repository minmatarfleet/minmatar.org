"""The alliance's own creator accounts (Minmatar Fleet YouTube, Twitch, Reddit).

They belong to a service user instead of a pilot, so they don't take a
member's slot, they show as "Minmatar Fleet", and nothing is lost when the
person who linked them leaves. Only superusers link them, from the Django
admin (creators.admin).
"""

from __future__ import annotations

from django.contrib.auth.models import User
from django.db import transaction

from creators.clients.reddit import normalize_reddit_username
from creators.models import CreatorAccount, CreatorProvider

# Discord usernames are [a-z0-9_.] only, and site usernames come from Discord,
# so no pilot can ever hold a name with a hyphen.
OFFICIAL_USERNAME = "minmatar-fleet"
OFFICIAL_REDDIT_USERNAME = "MinmatarFleet"


def official_user() -> User:
    """The service user that owns the alliance accounts. It can't log in."""
    user, created = User.objects.get_or_create(
        username=OFFICIAL_USERNAME,
        defaults={"is_active": False},
    )
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
    elif user.is_active or hasattr(user, "discord_user"):
        # Never hand the alliance's tokens to an account someone can log in to.
        raise RuntimeError(
            f"User {OFFICIAL_USERNAME!r} is a real account, not the service user"
        )
    return user


def official_accounts():
    return CreatorAccount.objects.filter(user__username=OFFICIAL_USERNAME)


@transaction.atomic
def link_official_reddit(
    username: str = OFFICIAL_REDDIT_USERNAME,
) -> CreatorAccount:
    """Track a Reddit user's public posts as the alliance's own.

    A member may have linked the alliance account as theirs before this
    existed. Their account moves over (keeping its posts) instead of being
    refused, since the name is the alliance's.
    """
    name = normalize_reddit_username(username)
    if not name:
        raise ValueError("username_required")
    owner = official_user()
    platform_user_id = name.lower()
    defaults = {
        "platform_user_id": platform_user_id,
        "platform_username": name,
        "access_token": "",
        "refresh_token": "",
        "token_expires_at": None,
        "scopes": [],
        "extra": {},
        "token_invalid": False,
    }
    held = (
        CreatorAccount.objects.select_for_update()
        .filter(
            provider=CreatorProvider.REDDIT, platform_user_id=platform_user_id
        )
        .exclude(user=owner)
        .first()
    )
    if held is not None:
        # Make room: the official user has one account per provider.
        CreatorAccount.objects.filter(
            user=owner, provider=CreatorProvider.REDDIT
        ).delete()
        held.user = owner
        for field, value in defaults.items():
            setattr(held, field, value)
        held.save()
        return held
    current = CreatorAccount.objects.filter(
        user=owner, provider=CreatorProvider.REDDIT
    ).first()
    if current is not None and current.platform_user_id != platform_user_id:
        # Another name: its posts aren't this account's, start clean.
        current.delete()
    account, _ = CreatorAccount.objects.update_or_create(
        user=owner, provider=CreatorProvider.REDDIT, defaults=defaults
    )
    return account
