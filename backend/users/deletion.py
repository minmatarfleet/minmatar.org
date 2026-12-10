"""Deleting your own account (#3225, #3226).

Deletion is immediate and irreversible. The confirmation lists what changes
(``summary``) and the pilot types their main character's name, which the
delete endpoint checks again here (``confirmation_matches``).

Deleting the ``User`` cascades to its ESI tokens and Discord link, but
``EveCharacter.user`` and ``EveFleetShipReimbursement.user`` are SET_NULL:
characters are unlinked and SRP requests stay on record.
"""

from __future__ import annotations

from discord.models import DiscordRole, DiscordUser
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacter
from srp.models import EveFleetShipReimbursement

# What a pilot without a main types instead.
NO_MAIN_CONFIRMATION = "DELETE"


def confirmation_name(user) -> str:
    """What the pilot types to delete the account: their main's name."""
    main = user_primary_character(user)
    return (main.character_name if main else "") or NO_MAIN_CONFIRMATION


def confirmation_matches(user, typed: str | None) -> bool:
    """Case and outer whitespace are ignored, as in the dialog."""
    expected = confirmation_name(user).strip().casefold()
    return bool(expected) and (typed or "").strip().casefold() == expected


def summary(user) -> dict:
    """What deleting the account changes, for the confirmation."""
    discord = DiscordUser.objects.filter(user=user).first()
    return {
        "has_main": user_primary_character(user) is not None,
        "characters": EveCharacter.objects.filter(user=user).count(),
        "srp_requests": EveFleetShipReimbursement.objects.filter(
            user=user
        ).count(),
        "discord_tag": discord.discord_tag if discord else None,
        "discord_roles": (
            DiscordRole.objects.filter(members=discord).count()
            if discord
            else 0
        ),
        "confirm_name": confirmation_name(user),
    }
