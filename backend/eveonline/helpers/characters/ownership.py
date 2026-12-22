"""What happens when a character changes accounts: log it, tell people."""

from django.conf import settings
from django.contrib.auth.models import User
from django.urls import reverse

from audit.helpers import record_audit
from audit.models import AuditEntry
from discord.outbox import queue_channel_message
from eveonline.helpers.characters.characters import (
    release_character_from_other_players,
    user_player,
)
from eveonline.models import EveCharacter


def _account(user: User | None) -> str:
    # Usernames follow Discord and change, so the id goes with them.
    return f"{user.username} (account {user.pk})" if user else "no account"


def character_changed_owner(
    character: EveCharacter,
    old_owner: User | None,
    new_owner: User | None,
    *,
    actor: User,
    how: str,
) -> AuditEntry | None:
    """Log a character's change of account, once the character is saved.

    The old account stops having it as its main, or it would keep the
    corporation roles that come with it.

    A character that leaves an account also posts to the People Team channel:
    corporation roles follow the character, so a person should see it. One
    that had no account (removed earlier, or never claimed) is only logged.

    Call it inside the transaction that saves the character: the message is
    queued on commit.
    """
    old_id = old_owner.pk if old_owner else None
    new_id = new_owner.pk if new_owner else None
    if old_id == new_id:
        return None
    release_character_from_other_players(
        character, user_player(new_owner) if new_owner else None
    )
    entry = record_audit(
        actor,
        f"{character.character_name} ({character.character_id}) moved from "
        f"{_account(old_owner)} to {_account(new_owner)}: {how}",
        "character_moved",
    )
    entry.character = character
    entry.save(update_fields=["character"])
    if old_owner is not None:
        path = reverse("admin:audit_auditentry_change", args=[entry.pk])
        queue_channel_message(
            settings.DISCORD_PEOPLE_TEAM_CHANNEL_ID,
            message=(
                f"**{character.character_name}** changed accounts: from "
                f"`{_account(old_owner)}` to `{_account(new_owner)}`, {how}. "
                "If nobody expected this, check with the pilot.\n"
                f"<{settings.SITE_URL.rstrip('/')}{path}>"
            ),
            context="character changed accounts",
        )
    return entry
