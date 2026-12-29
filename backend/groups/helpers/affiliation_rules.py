"""Which affiliation a pilot gets: the first ``AffiliationType``, highest
priority first, that their primary character matches.

The updater (``groups.tasks``) and the affiliation types page's dry run
(``groups.helpers.affiliation_types``) both match through here.
"""

from groups.models import AffiliationType, UserCommunityStatus

VIA_CHARACTER = "character"
VIA_CORPORATION = "corporation"
VIA_ALLIANCE = "alliance"
VIA_FACTION = "faction"
VIA_DEFAULT = "default"

# Why a status went to active in UserCommunityStatusHistory when nobody
# promoted the pilot: their type stopped taking trials.
REASON_NO_LONGER_ALLIANCE = "No longer Alliance"
REASON_FIX_TRIAL_COMMAND = "fix_trial_status_by_affiliation management command"
TRIAL_CLEARED_REASONS = (REASON_NO_LONGER_ALLIANCE, REASON_FIX_TRIAL_COMMAND)


def load_affiliation_rules() -> list[dict]:
    """Every type, highest priority first, with the ids on its lists."""
    affiliations = (
        AffiliationType.objects.order_by("-priority")
        .select_related("group")
        .prefetch_related(
            "characters", "corporations", "alliances", "factions"
        )
    )
    return [
        {
            "affiliation": affiliation,
            "character_ids": {
                character.character_id
                for character in affiliation.characters.all()
            },
            "corp_ids": {
                corporation.corporation_id
                for corporation in affiliation.corporations.all()
            },
            "alliance_ids": {
                alliance.alliance_id
                for alliance in affiliation.alliances.all()
            },
            "faction_ids": {
                faction.id for faction in affiliation.factions.all()
            },
        }
        for affiliation in affiliations
    ]


def qualifying_via(character, rule) -> str | None:
    """Why the character matches the rule, or None when it doesn't."""
    if character.character_id in rule["character_ids"]:
        return VIA_CHARACTER
    if (
        character.corporation_id
        and character.corporation_id in rule["corp_ids"]
    ):
        return VIA_CORPORATION
    if character.alliance_id and character.alliance_id in rule["alliance_ids"]:
        return VIA_ALLIANCE
    if character.faction_id and character.faction_id in rule["faction_ids"]:
        return VIA_FACTION
    if rule["affiliation"].default:
        return VIA_DEFAULT
    return None


def match_affiliation(character, rules) -> dict | None:
    """The rule the pilot gets: the first the character matches."""
    for rule in rules:
        if qualifying_via(character, rule):
            return rule
    return None


def ends_trial_or_leave(affiliation, status: str | None) -> bool:
    """A trial or leave status ends once the pilot's type (None for no
    type) doesn't take trials."""
    if affiliation and affiliation.requires_trial:
        return False
    return status in (
        UserCommunityStatus.STATUS_TRIAL,
        UserCommunityStatus.STATUS_ON_LEAVE,
    )
