"""Asking pilots to bring a ship, or to sell items our orders need."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.helpers.characters.identity import primary_refs_for_users
from groups.helpers.feature_access import can_use_feature
from idle_assets.helpers.access import FEATURE
from idle_assets.helpers.others import (
    ASK_LASTS,
    Pile,
    needed_from_pilots,
)
from idle_assets.helpers.overview import askable, holdings
from idle_assets.helpers.places import Staging, places, viewer_stagings
from idle_assets.helpers.scopes import Scope, record
from idle_assets.models import AssetAsk, AssetsRecord
from notifications.service import notify_user
from notifications.types.assets import ITEM_ASK_KEY, SHIP_ASK_KEY

# Enough for a place or a hull, not for the whole alliance at once.
ASKS_A_DAY = 60
# From everyone together, so a pilot with a full hangar isn't buried.
ASKS_A_PILOT_A_WEEK = 3
ANSWERS = {
    AssetAsk.Kind.SHIP: (
        AssetAsk.Answer.MOVING,
        AssetAsk.Answer.SELLING,
        AssetAsk.Answer.KEEPING,
    ),
    AssetAsk.Kind.ITEM: (AssetAsk.Answer.SELLING, AssetAsk.Answer.KEEPING),
}


class NotFound(Exception):
    """Something in the request isn't there for this person. The answer is
    the same whether it doesn't exist or isn't theirs to see."""


class TooMany(Exception):
    """The sender has asked enough for today."""


class NamesAPlace(Exception):
    """The note says where a ship is, and Discord mustn't."""


@dataclass(frozen=True)
class Asked:
    asked: int
    # Asked lately, asked enough this week, or can't open the page yet.
    skipped: int


def _visible(scope: Scope, viewer, kind: str, type_ids: set[int]) -> dict:
    """Key -> pile of everything this person may ask about."""
    if kind == AssetAsk.Kind.ITEM:
        seen = {pile.key: pile for pile in needed_from_pilots(scope)[1]}
    else:
        seen = askable(holdings(viewer, scope), viewer_stagings(viewer))
    return {
        key: pile for key, pile in seen.items() if pile.type_id in type_ids
    }


def _askable(piles: list[Pile], to: Staging | None) -> list[Pile]:
    """Without the pilots who shouldn't hear from us (again)."""
    now = timezone.now()
    earlier = list(
        AssetAsk.objects.filter(
            pilot_id__in={pile.user_id for pile in piles},
            created_at__gte=now - ASK_LASTS,
        )
    )
    asked = {
        (ask.pilot_id, ask.type_id, ask.from_location_id) for ask in earlier
    }
    this_week = [
        ask.pilot_id
        for ask in earlier
        if ask.created_at >= now - timedelta(days=7)
    ]
    left = {
        user.id: ASKS_A_PILOT_A_WEEK - this_week.count(user.id)
        for user in User.objects.filter(
            id__in={pile.user_id for pile in piles}, is_active=True
        )
        # While the pages are hidden nobody else gets a message about them.
        if can_use_feature(user, FEATURE)
    }
    found = places({pile.location_id for pile in piles})
    out = []
    for pile in piles:
        if pile.key in asked or left.get(pile.user_id, 0) <= 0:
            continue
        if to and to.has(found[pile.location_id]):
            continue
        left[pile.user_id] -= 1
        out.append(pile)
    return out


def _check_note(note: str, sender, piles: list[Pile]) -> None:
    names = {staging.name for staging in viewer_stagings(sender).all}
    for place in places({pile.location_id for pile in piles}).values():
        names |= {place.system_name, place.station}
    for name in names - {None, ""}:
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", note, re.I):
            raise NamesAPlace(name)


def _what(kind: str, name: str, count: int) -> str:
    if kind == AssetAsk.Kind.ITEM:
        return f"{count:,} {name}"
    return name if count == 1 else f"{count:,} {name}"


def ask(
    sender,
    scope: Scope,
    kind: str,
    keys: list[tuple[int, int, int]],
    to_location_id: int | None,
    note: str,
) -> Asked:
    """Ask the pilots of these piles, one message each. `keys` come from the
    browser, so every one is looked up in what the sender may see."""
    visible = _visible(scope, sender, kind, {key[1] for key in keys})
    keys = list(dict.fromkeys(keys))
    if not keys or any(key not in visible for key in keys):
        raise NotFound
    to = None
    if kind == AssetAsk.Kind.SHIP:
        to = next(
            (
                staging
                for staging in viewer_stagings(sender).all
                if staging.location_id == to_location_id
            ),
            None,
        )
        if to is None:
            raise NotFound
    piles = [visible[key] for key in keys]
    _check_note(note, sender, piles)
    names = dict(
        EveType.objects.filter(
            id__in={pile.type_id for pile in piles}
        ).values_list("id", "name")
    )
    with transaction.atomic():
        # Two presses, or two organizers at once, ask nobody twice. In order,
        # so that they can't wait for each other.
        list(
            User.objects.select_for_update()
            .filter(id__in={sender.id} | {pile.user_id for pile in piles})
            .order_by("id")
            .values_list("id", flat=True)
        )
        today = AssetAsk.objects.filter(
            asked_by=sender, created_at__gte=timezone.now() - timedelta(days=1)
        ).count()
        wanted = _askable(piles, to)
        if today + len(wanted) > ASKS_A_DAY:
            raise TooMany
        for pile in wanted:
            _send(
                AssetAsk.objects.create(
                    pilot_id=pile.user_id,
                    asked_by=sender,
                    kind=kind,
                    type_id=pile.type_id,
                    type_name=names[pile.type_id],
                    count=pile.count,
                    from_location_id=pile.location_id,
                    to_location_id=to.location_id if to else None,
                    note=note.strip(),
                )
            )
        if wanted:
            kinds = ", ".join(sorted({names[pile.type_id] for pile in wanted}))
            record(
                sender,
                AssetsRecord.Action.ASKED,
                f"{len({pile.user_id for pile in wanted})} pilots "
                f"({scope.name}) about: {kinds}",
            )
    return Asked(asked=len(wanted), skipped=len(piles) - len(wanted))


def _send(row: AssetAsk) -> None:
    main = primary_refs_for_users([row.asked_by_id]).get(row.asked_by_id)
    notify_user(
        row.pilot,
        SHIP_ASK_KEY if row.kind == AssetAsk.Kind.SHIP else ITEM_ASK_KEY,
        {
            "ask_id": row.pk,
            "what": _what(row.kind, row.type_name, row.count),
            "note": row.note,
            "asked_by": main[1] if main else "An organizer",
        },
        idempotency_key=f"asset-ask:{row.pk}",
    )


def open_asks(user) -> list[AssetAsk]:
    """What the pilot was asked and hasn't answered."""
    return list(
        AssetAsk.objects.filter(
            pilot=user,
            answer=AssetAsk.Answer.NONE,
            created_at__gte=timezone.now() - ASK_LASTS,
        )
    )


def answer(user, ask_id: int, value: str) -> AssetAsk:
    """The pilot's answer. They can change it while the ask is current."""
    row = AssetAsk.objects.filter(
        pk=ask_id, pilot=user, created_at__gte=timezone.now() - ASK_LASTS
    ).first()
    if row is None or value not in ANSWERS[row.kind]:
        raise NotFound
    row.answer = value
    row.answered_at = timezone.now()
    row.save(update_fields=["answer", "answered_at"])
    return row


def answer_from_discord(user, ask_id, says_yes: bool) -> str:
    """The buttons under the message. Returns what the bot says back."""
    over = "This ask is over. Thanks anyway."
    if not can_use_feature(user, FEATURE):
        return over
    row = AssetAsk.objects.filter(pk=ask_id, pilot=user).first()
    if row is None:
        return over
    is_item = row.kind == AssetAsk.Kind.ITEM
    if says_yes:
        value = AssetAsk.Answer.SELLING if is_item else AssetAsk.Answer.MOVING
    else:
        value = AssetAsk.Answer.KEEPING
    try:
        answer(user, row.pk, value)
    except NotFound:
        return over
    if not says_yes:
        return "Got it, it stays where it is."
    if is_item:
        return "Thank you. The contract to make is on your Assets page."
    return "Thank you. Your Assets page can plan the way."
