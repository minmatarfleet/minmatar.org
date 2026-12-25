"""Posting items, claiming them and giving them back."""

from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from eveonline.character_sync import (
    CONTRACT_ITEMS,
    CONTRACTS,
    ORDERS,
    SECTIONS_BY_NAME,
    WALLET,
    has_scopes,
    sync_soon,
)
from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCharacter
from groups.helpers.feature_access import can_use_feature
from market.models import (
    SourcingClaim,
    SourcingDelivery,
    SourcingItem,
    SourcingPosting,
    SourcingSettings,
)
from market.sourcing.pricing import prices
from market.sourcing.recommend import open_items, recommendations

Status = SourcingClaim.Status
# Whoever manages the market posts, and pays for, what pilots source.
MANAGE = "market.manage"
MAX_QUANTITY = 1_000_000
# Claims that hold on to part of an item: being sourced, or delivered.
HOLDING = (Status.ACTIVE, Status.DONE)


class SourcingError(Exception):
    """Refused, in words for the pilot."""


def can_post(user) -> bool:
    return can_use_feature(user, MANAGE)


def _can_read(character: EveCharacter | None, *sections: str) -> bool:
    return character is not None and all(
        has_scopes(character, SECTIONS_BY_NAME[name]) for name in sections
    )


def has_market_access(user) -> bool:
    """Whether the site sees the pilot's orders, purchases and contracts."""
    return _can_read(user_primary_character(user), ORDERS, WALLET, CONTRACTS)


def can_read_contracts(user) -> bool:
    """Whoever pays: the site finds the pilots' contracts in their list."""
    return _can_read(user_primary_character(user), CONTRACTS)


# Posting


def promised_isk() -> int:
    """The most we can still pay: what open postings ask for, and what is
    claimed of the ones that closed. Counted at the agreed prices, not at
    what a contract asked."""
    posted = open_items().aggregate(isk=Sum(F("quantity") * F("max_price")))
    paid = SourcingDelivery.objects.filter(
        claim__item__in=open_items(), paid_at__isnull=False
    ).aggregate(isk=Sum(F("quantity") * F("claim__item__max_price")))
    closed = _unpaid_isk(
        SourcingClaim.objects.filter(status=Status.ACTIVE).exclude(
            item__in=open_items()
        )
    )
    return int(posted["isk"] or 0) - int(paid["isk"] or 0) + closed


def post(user, quantities: dict[int, int]) -> SourcingPosting:
    """Post recommended items: ``{type_id: quantity}``."""
    character = user_primary_character(user)
    if not can_read_contracts(user):
        raise SourcingError("Give your main character contract access first.")
    if not quantities or any(
        not 1 <= quantity <= MAX_QUANTITY for quantity in quantities.values()
    ):
        raise SourcingError("Pick at least one item.")
    with transaction.atomic():
        # One posting at a time, so two can't pass the limit together.
        SourcingSettings.objects.get_or_create(pk=1)
        settings = SourcingSettings.objects.select_for_update().get(pk=1)
        recommended = recommendations()
        if recommended is None:
            raise SourcingError(
                "The recommendations are being worked out. Try again in a "
                "minute."
            )
        pay = {row["type_id"]: row["pay"] for row in recommended}
        if any(type_id not in pay for type_id in quantities):
            raise SourcingError(
                "One of these items isn't recommended any more. Reload the "
                "page."
            )
        cost = sum(pay[pk] * count for pk, count in quantities.items())
        room = settings.promised_limit - promised_isk()
        if cost > room:
            raise SourcingError(
                f"This could cost {cost:,} ISK, and {max(0, room):,} ISK is "
                "left of what we promise at once."
            )
        now = timezone.now()
        posting = SourcingPosting.objects.create(
            poster=user,
            character=character,
            created_at=now,
            due_at=now + timedelta(days=settings.deliver_days),
        )
        SourcingItem.objects.bulk_create(
            SourcingItem(
                posting=posting,
                eve_type_id=type_id,
                quantity=quantity,
                max_price=pay[type_id],
            )
            for type_id, quantity in quantities.items()
        )
    return posting


# Claiming


def left_of(item: SourcingItem) -> int:
    held = item.claims.filter(status__in=HOLDING).aggregate(n=Sum("quantity"))
    return max(0, item.quantity - (held["n"] or 0))


def unpaid_isk(user) -> int:
    """What the pilot's claims still promise them."""
    return _unpaid_isk(
        SourcingClaim.objects.filter(pilot=user, status=Status.ACTIVE)
    )


def _unpaid_isk(claims) -> int:
    total = claims.aggregate(isk=Sum(F("quantity") * F("unit_price")))
    paid = SourcingDelivery.objects.filter(
        claim__in=claims, paid_at__isnull=False
    ).aggregate(isk=Sum(F("quantity") * F("claim__unit_price")))
    return int(total["isk"] or 0) - int(paid["isk"] or 0)


def claimable_items():
    """Open items with time left to put a buy order up."""
    days = SourcingSettings.load().start_days
    return open_items().filter(
        posting__due_at__gt=timezone.now() + timedelta(days=days),
        posting__character__isnull=False,
        posting__poster__isnull=False,
    )


def earlier_claims(user, items) -> dict[int, list[SourcingClaim]]:
    """The pilot's claims on each item, paid ones aside."""
    out: dict[int, list[SourcingClaim]] = {item.pk: [] for item in items}
    for row in SourcingClaim.objects.filter(
        pilot=user, item__in=items
    ).exclude(status=Status.DONE):
        out[row.item_id].append(row)
    return out


def start_by(earlier: list[SourcingClaim], now, days: int):
    """When a buy order has to be up if the pilot claims the item now. Three
    days, counted from their first claim on it: giving it back and claiming
    it again doesn't start them over."""
    if any(row.status == Status.ACTIVE for row in earlier):
        raise SourcingError("You already claimed this item.")
    first = min((row.start_by for row in earlier), default=None)
    if first is None:
        return now + timedelta(days=days)
    if first <= now or any(
        row.status in (Status.NOT_STARTED, Status.LATE) for row in earlier
    ):
        raise SourcingError(
            "Your last claim on this item ended, so it's for others now."
        )
    return first


def claim(user, item_id: int, quantity: int, price: int) -> SourcingClaim:
    """``price`` is what the pilot saw for one: they are never paid less
    without being told."""
    if not has_market_access(user):
        raise SourcingError("Give us market access first.")
    if quantity < 1:
        raise SourcingError("Claim at least one.")
    settings = SourcingSettings.load()
    with transaction.atomic():
        # The pilot's claims one at a time, so a double click can't pass
        # their limit.
        type(user).objects.select_for_update().get(pk=user.pk)
        item = (
            SourcingItem.objects.select_for_update()
            .filter(pk=item_id, pk__in=claimable_items().values("pk"))
            .first()
        )
        if item is None:
            raise SourcingError("This item isn't needed any more.")
        now = timezone.now()
        starts = start_by(
            earlier_claims(user, [item])[item.pk], now, settings.start_days
        )
        if item.posting.poster_id == user.pk:
            raise SourcingError("You posted this, so others source it.")
        left = left_of(item)
        if quantity > left:
            raise SourcingError(f"Only {left:,} are left.")
        today = prices([item.eve_type_id]).get(item.eve_type_id)
        if today is None:
            raise SourcingError("We have no Jita price for this item now.")
        pay = min(today.pay, item.max_price)
        if pay < price:
            raise SourcingError(
                f"We now pay {pay:,} ISK each. Check it and claim again."
            )
        room = settings.pilot_limit - unpaid_isk(user)
        if quantity * pay > room:
            raise SourcingError(
                f"You can claim {max(0, room):,} ISK more until your other "
                "items are paid."
            )
        row = SourcingClaim.objects.create(
            item=item,
            pilot=user,
            character=user_primary_character(user),
            quantity=quantity,
            unit_price=pay,
            claimed_at=now,
            start_by=starts,
            due_at=item.posting.due_at,
        )
    sync_soon(
        EveCharacter.objects.filter(user=user).values_list("pk", flat=True),
        [ORDERS, WALLET],
    )
    sync_soon([item.posting.character_id], [CONTRACTS, CONTRACT_ITEMS])
    return row


def delivered(claim_row: SourcingClaim) -> int:
    """How many are on a contract that counts, paid or not."""
    return sum(row.quantity for row in claim_row.deliveries.all())


def close(claim_row: SourcingClaim, status: str) -> None:
    claim_row.status = status
    claim_row.closed_at = timezone.now()
    claim_row.problem = ""
    claim_row.save()


@transaction.atomic
def give_back(user, claim_id: int) -> SourcingClaim:
    """What isn't on a contract yet is for the others again."""
    row = (
        SourcingClaim.objects.select_for_update()
        .filter(pk=claim_id, pilot=user, status=Status.ACTIVE)
        .first()
    )
    if row is None:
        raise SourcingError("This claim ended already.")
    held = delivered(row)
    if held >= row.quantity:
        raise SourcingError("Your contract is up already.")
    if held == 0:
        close(row, Status.GIVEN_BACK)
        return row
    keep(row, held)
    return row


def keep(claim_row: SourcingClaim, quantity: int) -> None:
    """The claim is for what was delivered, and ends once that is paid."""
    claim_row.quantity = quantity
    claim_row.problem = ""
    if all(row.paid_at for row in claim_row.deliveries.all()):
        close(claim_row, Status.DONE)
    else:
        claim_row.save()
