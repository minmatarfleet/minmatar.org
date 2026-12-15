"""Reads for the affiliation types page (#3004): each type's corporations,
and a dry run of what adding or removing a corporation would do.

The dry run matches the corporation's pilots with the updater's own
functions (``groups.helpers.affiliation_rules``), once as the lists are
and once as they would be. It writes nothing.
"""

from __future__ import annotations

from collections import Counter

from django.db.models import Count

from eveonline.models import EveCharacter, EveCorporation, EvePlayer
from groups.helpers.affiliation_rules import (
    ends_trial_or_leave,
    load_affiliation_rules,
    match_affiliation,
    qualifying_via,
)
from groups.models import AffiliationType, UserCommunityStatus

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


def search_corporations(affiliation: AffiliationType, query: str):
    """Any known corporation (name or ticker) not yet on the type's list."""
    query = query.strip()
    if len(query) < SEARCH_MIN_LENGTH:
        return []
    # Tracked only: untracked rows are names kept for pilots' histories.
    tracked = EveCorporation.objects.filter(tracked=True)
    matches = tracked.filter(name__icontains=query) | tracked.filter(
        ticker__iexact=query
    )
    return list(
        matches.exclude(pk__in=affiliation.corporations.values("pk"))
        .exclude(name__isnull=True)
        .order_by("name")[:SEARCH_LIMIT]
    )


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
    rules = load_affiliation_rules()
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
        before = match_affiliation(character, rules)
        after = match_affiliation(character, after_rules)
        old = before["affiliation"] if before else None
        new = after["affiliation"] if after else None
        status = statuses.get(user_id)
        if getattr(old, "pk", None) == getattr(new, "pk", None):
            kept = names.get(new.pk) if new else None
            # How they hold it: as things are when adding, and without the
            # corporation's entry when taking it off.
            holding = before if add else after
            keeps[
                (kept, qualifying_via(character, holding) if holding else None)
            ] += 1
            continue
        moves[
            (names[old.pk] if old else None, names[new.pk] if new else None)
        ] += 1
        if new is not None and new.requires_trial:
            if status is None:
                trials_starting += 1
        elif ends_trial_or_leave(new, status):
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
