"""Reads for the affiliation types page (#3004): each type's corporations,
and a dry run of what adding or removing a corporation would do.

The dry run uses the updater's own rules and matching
(``groups.tasks``) on the corporation's pilots, once as the lists are and
once as they would be. It writes nothing.
"""

from __future__ import annotations

from collections import Counter

from django.db.models import Count

from eveonline.models import EveCharacter, EveCorporation, EvePlayer
from groups.helpers.corporation_affiliations import (
    VIA_ALLIANCE,
    VIA_CORPORATION,
    VIA_DEFAULT,
    VIA_FACTION,
)
from groups.models import (
    AffiliationType,
    CorporationAffiliationChange,
    UserCommunityStatus,
)
from groups.tasks import (
    _load_affiliation_rules,
    _user_qualifies_for_affiliation,
)

VIA_CHARACTER = "character"
HISTORY_LIMIT = 20
SEARCH_LIMIT = 10
SEARCH_MIN_LENGTH = 2


def affiliation_types():
    """Highest priority first, each with its corporation count."""
    return (
        AffiliationType.objects.select_related("group")
        .annotate(corporation_count=Count("corporations"))
        .order_by("-priority")
    )


def pilot_mains(corporation_ids) -> dict[int, dict[int, EveCharacter]]:
    """Corporation id -> {user id: main} for the pilots the updater would
    place by that corporation: their main is in it, or they have no main
    and their only character is (the updater then makes it the main)."""
    ids = [cid for cid in corporation_ids if cid]
    mains: dict[int, dict[int, EveCharacter]] = {cid: {} for cid in ids}
    for player in EvePlayer.objects.filter(
        primary_character__corporation_id__in=ids, user__isnull=False
    ).select_related("primary_character"):
        character = player.primary_character
        mains[character.corporation_id][player.user_id] = character
    without_main = list(
        EveCharacter.objects.filter(
            corporation_id__in=ids, user__isnull=False
        ).exclude(
            user_id__in=EvePlayer.objects.filter(
                primary_character__isnull=False, user__isnull=False
            ).values("user_id")
        )
    )
    owned = dict(
        EveCharacter.objects.filter(
            user_id__in=[c.user_id for c in without_main]
        )
        .values_list("user_id")
        .annotate(total=Count("pk"))
    )
    for character in without_main:
        if owned.get(character.user_id) == 1:
            mains[character.corporation_id][character.user_id] = character
    return mains


def listed_corporations(affiliation: AffiliationType):
    corporations = list(affiliation.corporations.order_by("name"))
    mains = pilot_mains([c.corporation_id for c in corporations])
    return [
        (corporation, len(mains.get(corporation.corporation_id, {})))
        for corporation in corporations
    ]


def type_history(affiliation: AffiliationType):
    return list(
        CorporationAffiliationChange.objects.filter(
            affiliation=affiliation
        ).select_related("changed_by", "corporation")[:HISTORY_LIMIT]
    )


def search_corporations(affiliation: AffiliationType, query: str):
    """Any known corporation (name or ticker) not yet on the type's list."""
    query = query.strip()
    if len(query) < SEARCH_MIN_LENGTH:
        return []
    matches = EveCorporation.objects.filter(
        name__icontains=query
    ) | EveCorporation.objects.filter(ticker__iexact=query)
    return list(
        matches.exclude(pk__in=affiliation.corporations.values("pk"))
        .exclude(name__isnull=True)
        .order_by("name")[:SEARCH_LIMIT]
    )


def _match(character, rules):
    """The rule the updater would stop at, or None."""
    for rule in rules:
        if _user_qualifies_for_affiliation(character, rule):
            return rule
    return None


def _via(character, rule) -> str:
    if character.character_id in rule["character_ids"]:
        return VIA_CHARACTER
    if character.corporation_id in rule["corp_ids"]:
        return VIA_CORPORATION
    if character.alliance_id in rule["alliance_ids"]:
        return VIA_ALLIANCE
    if character.faction_id in rule["faction_ids"]:
        return VIA_FACTION
    return VIA_DEFAULT


def _with_corporation(rules, affiliation, corporation_id: int, add: bool):
    """Copies of the rules with the corporation on or off this type."""
    changed = []
    for rule in rules:
        if rule["affiliation"].pk == affiliation.pk:
            corp_ids = set(rule["corp_ids"])
            if add:
                corp_ids.add(corporation_id)
            else:
                corp_ids.discard(corporation_id)
            rule = {**rule, "corp_ids": corp_ids}
        changed.append(rule)
    return changed


def impact(affiliation, corporation: EveCorporation, add: bool) -> dict:
    corporation_id = corporation.corporation_id
    mains = pilot_mains([corporation_id])[corporation_id]
    rules = _load_affiliation_rules()
    names = {r["affiliation"].pk: r["affiliation"].group.name for r in rules}
    after_rules = _with_corporation(rules, affiliation, corporation_id, add)
    statuses = dict(
        UserCommunityStatus.objects.filter(
            user_id__in=list(mains)
        ).values_list("user_id", "status")
    )
    moves: Counter = Counter()
    keeps: Counter = Counter()
    endings: Counter = Counter()
    trials_starting = 0
    for user_id, character in mains.items():
        before = _match(character, rules)
        after = _match(character, after_rules)
        old = before["affiliation"] if before else None
        new = after["affiliation"] if after else None
        status = statuses.get(user_id)
        if getattr(old, "pk", None) == getattr(new, "pk", None):
            kept = names.get(new.pk) if new else None
            # How they hold it: as things are when adding, and without the
            # corporation's entry when taking it off.
            holding = before if add else after
            keeps[(kept, _via(character, holding) if holding else None)] += 1
            continue
        moves[
            (names[old.pk] if old else None, names[new.pk] if new else None)
        ] += 1
        if new is not None and new.requires_trial:
            if status is None:
                trials_starting += 1
        elif status in (
            UserCommunityStatus.STATUS_TRIAL,
            UserCommunityStatus.STATUS_ON_LEAVE,
        ):
            endings[status] += 1
    return {
        "pilots": len(mains),
        "moves": [
            {"from_type": old, "to_type": new, "count": count}
            for (old, new), count in moves.most_common()
        ],
        "keeps": [
            {"affiliation": name, "via": via, "count": count}
            for (name, via), count in keeps.most_common()
        ],
        "trials_starting": trials_starting,
        "trials_ending": endings[UserCommunityStatus.STATUS_TRIAL],
        "leave_ending": endings[UserCommunityStatus.STATUS_ON_LEAVE],
    }
