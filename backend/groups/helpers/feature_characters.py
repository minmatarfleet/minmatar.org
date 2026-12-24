"""The characters added to a feature that is still in testing.

A feature with the ``characters`` scope is open to the owners of the
characters its managers add by name, as campaign coordinators are added.
Access itself is decided in ``groups.helpers.feature_access``; this module
reads and changes the list. See docs/auth/authorization.md, "Added
characters".
"""

from __future__ import annotations

from django.db import transaction

from audit.helpers import record_change
from campaigns.services.coordinators import lookup
from groups.features.registry import FEATURE_DEFINITIONS, FeatureDefinition
from groups.features.types import FeatureScope
from groups.helpers.feature_access import can_use_feature
from groups.models import FeatureCharacter


def listed_feature(code: str) -> FeatureDefinition | None:
    """The feature, when its access is a list of characters."""
    definition = FEATURE_DEFINITIONS.get(code)
    if definition is None or definition.scope != FeatureScope.CHARACTERS:
        return None
    return definition


def can_manage_characters(user, definition: FeatureDefinition) -> bool:
    # Without ``managed_by`` only a superuser passes.
    return can_use_feature(user, definition.managed_by)


def list_character(code: str, character, by=None) -> bool:
    """Put a character on the list. False when it was already there."""
    _, created = FeatureCharacter.objects.get_or_create(
        code=code,
        character_id=character.character_id,
        defaults={
            "character_name": character.character_name,
            "added_by": by,
        },
    )
    return created


def add_character(definition: FeatureDefinition, name: str, by) -> None:
    """Add the character with exactly this name, on the site or not.

    Raises ``campaigns.services.coordinators.NotFound``.
    """
    # May ask ESI, so it stays outside the transaction.
    found = lookup(name)
    character = FeatureCharacter(
        character_id=found["character_id"],
        character_name=found["character_name"],
    )
    with transaction.atomic():
        if list_character(definition.code, character, by):
            record_change(
                by,
                f"{definition.label}: added {character.character_name}, "
                "who can now see it",
            )


@transaction.atomic
def remove_character(
    definition: FeatureDefinition, character_id: int, by
) -> None:
    entry = FeatureCharacter.objects.filter(
        code=definition.code, character_id=character_id
    ).first()
    if entry is None:
        return
    entry.delete()
    record_change(by, f"{definition.label}: removed {entry.character_name}")
