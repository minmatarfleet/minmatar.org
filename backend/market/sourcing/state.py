"""What the Sourcing tab reads."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from django.db.models import Q
from django.utils import timezone
from pydantic import BaseModel

from market.helpers.pricing import baseline_location
from market.models import SourcingClaim, SourcingItem, SourcingSettings
from market.sourcing import pricing, service
from market.sourcing.recommend import open_items, recommendations

Status = SourcingClaim.Status
# How long an ended claim stays on the pilot's list.
SHOW_ENDED_FOR = timedelta(days=14)


class SourcingNeed(BaseModel):
    item_id: int
    type_id: int
    name: str
    quantity: int  # still to claim
    wanted: int  # posted in all
    pay: int
    jita_buy: int
    isk_needed: int  # to buy one at Jita buy, with the broker's fee
    make: int  # at most, on one
    start_by: datetime  # for a buy order, if the pilot claims now
    due_at: datetime


class SourcingMine(BaseModel):
    claim_id: int
    type_id: int
    name: str
    quantity: int
    unit_price: int
    # Waiting for a buy order, buying, contract up, or how it ended.
    stage: str
    problem: str
    start_by: datetime
    due_at: datetime
    closed_at: datetime | None
    delivered: int
    jita_buy: int | None
    stay_under: int  # above it, buying loses the pilot ISK
    contract_to: str
    can_give_back: bool


class SourcingClaimant(BaseModel):
    character_id: int | None
    character_name: str
    quantity: int
    delivered: int
    started: bool
    start_by: datetime
    due_at: datetime


class SourcingPosted(BaseModel):
    item_id: int
    type_id: int
    name: str
    wanted: int
    claimed: int
    delivered: int
    due_at: datetime
    claims: list[SourcingClaimant]


class SourcingRecommended(BaseModel):
    type_id: int
    name: str
    used: int
    spiked: int
    substituted: int
    quantity: int
    jita_buy: int
    jita_sell: int
    usual: int
    pay: int
    save: int


class SourcingManage(BaseModel):
    """For whoever posts and pays."""

    posted: list[SourcingPosted]
    # None while the first ones are being worked out.
    recommended: list[SourcingRecommended] | None
    room_isk: int  # what can still be promised
    deliver_days: int
    # The main character's contracts can be read, so they can post.
    can_post: bool


class SourcingState(BaseModel):
    has_access: bool  # the pilot gave market access, so they can claim
    room_isk: int  # what the pilot can still claim
    contract_from: str
    needed: list[SourcingNeed]
    mine: list[SourcingMine]
    manage: SourcingManage | None


def _held(item_ids) -> dict[int, int]:
    out: dict[int, int] = defaultdict(int)
    for item_id, quantity in SourcingClaim.objects.filter(
        item_id__in=item_ids, status__in=service.HOLDING
    ).values_list("item_id", "quantity"):
        out[item_id] += quantity
    return out


def _needed(user, today, settings) -> list[SourcingNeed]:
    items = list(
        service.claimable_items()
        .exclude(posting__poster=user)
        .select_related("eve_type", "posting")
    )
    held = _held([item.pk for item in items])
    now = timezone.now()
    earlier = service.earlier_claims(user, items)
    out = []
    for item in items:
        price = today(item.eve_type_id)
        left = item.quantity - held[item.pk]
        if price is None or left <= 0:
            continue
        try:
            start_by = service.start_by(
                earlier[item.pk], now, settings.start_days
            )
        except service.SourcingError:
            # Claimed already, or their claim ended: it's for others.
            continue
        pay = min(price.pay, item.max_price)
        out.append(
            SourcingNeed(
                item_id=item.pk,
                type_id=item.eve_type_id,
                name=item.eve_type.name,
                quantity=left,
                wanted=item.quantity,
                pay=pay,
                jita_buy=price.buy,
                isk_needed=pricing.needed_isk(price.buy, 1),
                make=price.make(pay),
                start_by=start_by,
                due_at=item.posting.due_at,
            )
        )
    return sorted(out, key=lambda row: (-row.make * row.quantity, row.name))


def _stage(claim: SourcingClaim, delivered: int) -> str:
    if claim.status != Status.ACTIVE:
        return claim.status
    if delivered >= claim.quantity:
        return "contract_up"
    return "buying" if claim.started_at else "waiting"


def _mine(user, today) -> list[SourcingMine]:
    claims = (
        SourcingClaim.objects.filter(
            Q(status=Status.ACTIVE)
            | Q(closed_at__gte=timezone.now() - SHOW_ENDED_FOR),
            pilot=user,
        )
        .exclude(status=Status.GIVEN_BACK)
        .select_related("item__eve_type", "item__posting__character")
        .prefetch_related("deliveries")
    )
    out = []
    for claim in claims:
        delivered = service.delivered(claim)
        price = today(claim.item.eve_type_id)
        payer = claim.item.posting.character
        out.append(
            SourcingMine(
                claim_id=claim.pk,
                type_id=claim.item.eve_type_id,
                name=claim.item.eve_type.name,
                quantity=claim.quantity,
                unit_price=claim.unit_price,
                stage=_stage(claim, delivered),
                problem=claim.problem,
                start_by=claim.start_by,
                due_at=claim.due_at,
                closed_at=claim.closed_at,
                delivered=delivered,
                jita_buy=price.buy if price else None,
                stay_under=int(claim.unit_price / (1 + pricing.BROKER_FEE)),
                contract_to=payer.character_name if payer else "",
                can_give_back=claim.status == Status.ACTIVE
                and delivered < claim.quantity,
            )
        )
    return sorted(out, key=lambda row: (row.closed_at is not None, row.name))


def _posted() -> list[SourcingPosted]:
    items = (
        SourcingItem.objects.filter(
            Q(pk__in=open_items().values("pk"))
            | Q(claims__status=Status.ACTIVE)
        )
        .distinct()
        .select_related("eve_type", "posting")
        .prefetch_related("claims__character", "claims__deliveries")
    )
    out = []
    for item in items:
        claims = [
            claim
            for claim in item.claims.all()
            if claim.status in service.HOLDING
        ]
        counts = {claim.pk: service.delivered(claim) for claim in claims}
        out.append(
            SourcingPosted(
                item_id=item.pk,
                type_id=item.eve_type_id,
                name=item.eve_type.name,
                wanted=item.quantity,
                claimed=sum(claim.quantity for claim in claims),
                delivered=sum(counts.values()),
                due_at=item.posting.due_at,
                claims=[
                    SourcingClaimant(
                        character_id=(
                            claim.character.character_id
                            if claim.character
                            else None
                        ),
                        character_name=(
                            claim.character.character_name
                            if claim.character
                            else ""
                        ),
                        quantity=claim.quantity,
                        delivered=counts[claim.pk],
                        started=claim.started_at is not None,
                        start_by=claim.start_by,
                        due_at=claim.due_at,
                    )
                    for claim in claims
                ],
            )
        )
    return sorted(out, key=lambda row: (row.due_at, row.name))


def _manage(user, settings) -> SourcingManage:
    return SourcingManage(
        posted=_posted(),
        recommended=recommendations(),
        room_isk=max(0, settings.promised_limit - service.promised_isk()),
        deliver_days=settings.deliver_days,
        can_post=service.can_read_contracts(user),
    )


def state(user) -> SourcingState:
    settings = SourcingSettings.load()
    jita = baseline_location()
    types = set(
        service.claimable_items().values_list("eve_type_id", flat=True)
    ) | set(
        SourcingClaim.objects.filter(
            pilot=user, status=Status.ACTIVE
        ).values_list("item__eve_type_id", flat=True)
    )
    today = pricing.prices(types).get
    return SourcingState(
        has_access=service.has_market_access(user),
        room_isk=max(0, settings.pilot_limit - service.unpaid_isk(user)),
        contract_from=jita.location_name if jita else "",
        needed=_needed(user, today, settings),
        mine=_mine(user, today),
        manage=_manage(user, settings) if service.can_post(user) else None,
    )
