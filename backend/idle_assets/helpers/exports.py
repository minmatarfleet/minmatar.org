"""Freight Exports: ships nobody flies at NPC stations, bought by a freighter
pilot to sell in Jita.

A hauler sees what a station holds in total. A pilot's name and ships show
only once that pilot says yes, and only what they ticked. The site moves
nothing: the pilot makes a contract in game.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import timedelta
from typing import Iterable

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.helpers.characters.identity import (
    owned_by_q,
    primary_characters_for_users,
)
from eveonline.models import (
    EveCharacter,
    EveCharacterAsset,
    EveCharacterSyncState,
    EveLocation,
)
from freight.helpers.discord_posts import format_isk
from groups.helpers.feature_access import can_use_feature
from idle_assets.helpers.access import FEATURE
from idle_assets.helpers.export_contracts import (
    BOUGHT,
    LAPSED,
    SAID_YES,
    Standing,
    contract_standings,
)
from idle_assets.helpers.hull_use import hull_uses, saved_hull_uses
from idle_assets.helpers.places import (
    NPC_STATIONS,
    Place,
    places,
    security_of,
)
from idle_assets.helpers.scopes import in_alliance, record
from idle_assets.helpers.ships import (
    CAPITAL_GROUP_IDS,
    IDLE_AFTER,
    SUPER_GROUP_IDS,
    WORTHLESS_GROUP_IDS,
    doctrine_hulls,
)
from idle_assets.models import (
    AssetsRecord,
    ExportContract,
    ExportContractShip,
    ExportInvite,
    ExportOffer,
    PrivateAssets,
)
from industry.helpers.freight_costs import eve_type_volume_m3
from market.helpers.pricing import get_prices_by_type_id
from notifications.service import notify_users
from notifications.types.assets import EXPORT_OFFER_KEY

EXPORT_FEATURE = "idle_assets.export"
# Freighters, jump freighters and the Rorqual are capitals as well.
NOT_SOLD_GROUP_IDS = (
    CAPITAL_GROUP_IDS | SUPER_GROUP_IDS | WORTHLESS_GROUP_IDS | {513, 902, 883}
)
# Fewer, and a total would say who has what.
MIN_PILOTS = 5
OFFER_LASTS = timedelta(days=10)
# ESI's own copy of a character's assets can be this old.
ASSETS_LAG = timedelta(hours=1)
OPEN_OFFERS = 3
OFFERS_A_DAY = 3
# From every hauler together.
OFFERS_A_PILOT_A_WEEK = 2


class NotFound(Exception):
    """Not there for this person: the same answer as for what isn't there."""


class Refused(Exception):
    """With what to tell the person."""


@dataclass(frozen=True)
class Lot:
    """Ships of a kind on one character at one station."""

    user_id: int
    character_id: int
    type_id: int
    type_name: str
    location_id: int
    count: int
    worth: int
    m3: float


@dataclass(frozen=True)
class StationTotal:
    place: Place
    security: float | None
    pilots: int
    m3: int
    worth: int


def is_hauler(user) -> bool:
    """Asked on every request, and of an offer's hauler too: whoever loses
    the role or leaves stops buying at once."""
    return (
        can_use_feature(user, FEATURE)
        and can_use_feature(user, EXPORT_FEATURE)
        and (user.is_superuser or in_alliance(user))
    )


def _places_we_fly_from() -> tuple[set[int], set[int]]:
    """Every staging and deployment, also one this viewer may not know of."""
    rows = list(
        EveLocation.objects.filter(
            Q(staging_active=True) | Q(deployment_active=True)
        ).values_list("location_id", "solar_system_id")
    )
    return {row[0] for row in rows}, {row[1] for row in rows if row[1]}


def lots(user_id: int | None = None, location_id: int | None = None):
    """What could be sold: idle, no capital or doctrine ship, at an NPC
    station we don't fly from, with a price in Jita."""
    rows = EveCharacterAsset.objects.filter(
        character__alliance_id__in=sorted(FL33T_MEMBER_ALLIANCE_IDS),
        character__esi_deleted=False,
        in_asset_safety=False,
    )
    if user_id is not None:
        rows = rows.filter(owned_by_q(user_id, "character__"))
    rows = rows.annotate(
        owner=Coalesce(
            F("character__user_id"), F("character__token__user_id")
        ),
        place=Coalesce(F("root_location_id"), F("location_id")),
    ).filter(owner__isnull=False)
    if location_id is not None:
        rows = rows.filter(place=location_id)
    hulls = doctrine_hulls()
    not_sold = EveType.objects.filter(eve_group_id__in=NOT_SOLD_GROUP_IDS)
    grouped = list(
        rows.filter(place__gte=NPC_STATIONS.start, place__lt=NPC_STATIONS.stop)
        # In the database: the alliance has some 49,000 rows at stations.
        .exclude(type_id__in=not_sold.values("id"))
        .exclude(type_id__in=list(hulls.at))
        .order_by()
        .values_list("owner", "character__character_id", "type_id", "place")
        .annotate(units=Sum("quantity"))
    )
    types = EveType.objects.in_bulk({row[2] for row in grouped})
    prices = get_prices_by_type_id(sorted(types))
    # Live for the pilot themselves, else the last rebuild's. A hull that
    # isn't in there yet isn't offered for.
    uses = (
        hull_uses([user_id])
        if user_id is not None
        else saved_hull_uses({row[0] for row in grouped})
    )
    since = timezone.now() - IDLE_AFTER
    our_places, our_systems = _places_we_fly_from()
    grouped = [
        row
        for row in grouped
        if prices.get(row[2])
        and (use := uses.get((row[0], row[2])))
        and not (use.last_used and use.last_used >= since)
        and row[3] not in our_places
    ]
    found = places({row[3] for row in grouped})
    return [
        Lot(
            user_id=owner,
            character_id=character_id,
            type_id=type_id,
            type_name=types[type_id].name,
            location_id=place,
            count=units,
            worth=prices[type_id] * units,
            m3=eve_type_volume_m3(types[type_id]) * units,
        )
        for owner, character_id, type_id, place, units in grouped
        if found[place].system_id and found[place].system_id not in our_systems
    ]


def rounded(value: float) -> int:
    """Two figures, down: 1,870,000 is 1,800,000."""
    whole = int(value)
    step = 10 ** max(len(str(whole)) - 2, 0)
    return whole // step * step


def rounded_pilots(count: int) -> int:
    """In fives, down. 0 for fewer than five."""
    return count // MIN_PILOTS * MIN_PILOTS


def _for_haulers(
    viewer, location_id: int | None = None
) -> dict[int, list[Lot]]:
    """Location -> what others who share have there, five pilots or more."""
    private = set(PrivateAssets.objects.values_list("user_id", flat=True))
    by_place: dict[int, list[Lot]] = defaultdict(list)
    for lot in lots(location_id=location_id):
        if lot.user_id != viewer.id and lot.user_id not in private:
            by_place[lot.location_id].append(lot)
    return {
        place: rows
        for place, rows in by_place.items()
        if len({lot.user_id for lot in rows}) >= MIN_PILOTS
    }


def station_totals(viewer) -> list[StationTotal]:
    by_place = _for_haulers(viewer)
    found = places(by_place)
    security = security_of(found.values())
    out = [
        StationTotal(
            place=found[location_id],
            security=security.get(found[location_id].system_id),
            pilots=rounded_pilots(len({lot.user_id for lot in rows})),
            m3=rounded(sum(lot.m3 for lot in rows)),
            worth=rounded(sum(lot.worth for lot in rows)),
        )
        for location_id, rows in by_place.items()
    ]
    out.sort(key=lambda row: (-row.worth, row.place.full_name or ""))
    return out


def price(lot: Lot, percent: int) -> int:
    return lot.worth * percent // 100


def day(moment) -> str:
    return f"{moment:%b} {moment.day}"


def _reachable(user_ids: set[int]) -> list[User]:
    """While the pages are hidden nobody else gets a message about them."""
    return [
        user
        for user in User.objects.filter(id__in=user_ids, is_active=True)
        if can_use_feature(user, FEATURE)
    ]


def _with_room(pilots: list[User]) -> list[User]:
    """Without the pilots who heard enough from haulers this week."""
    this_week = Counter(
        ExportInvite.objects.filter(
            pilot__in=pilots,
            created_at__gte=timezone.now() - timedelta(days=7),
        ).values_list("pilot_id", flat=True)
    )
    return [
        pilot
        for pilot in pilots
        if this_week[pilot.id] < OFFERS_A_PILOT_A_WEEK
    ]


def _cheapest(rows: list[Lot], percent: int) -> int:
    """The least a pilot can tick: all their ships of a kind."""
    kinds: Counter = Counter()
    for lot in rows:
        kinds[lot.user_id, lot.type_id] += price(lot, percent)
    return min(kinds.values())


def _worth_to(pilot, rows: list[Lot], percent: int, budget: int) -> dict:
    theirs = [lot for lot in rows if lot.user_id == pilot.id]
    isk = sum(price(lot, percent) for lot in theirs)
    return {
        "isk": (
            format_isk(isk) if isk <= budget else f"Up to {format_isk(budget)}"
        ),
        "ships": sum(lot.count for lot in theirs),
    }


def make_offer(
    hauler, location_id: int, percent: int, budget: int
) -> ExportOffer:
    rows = _for_haulers(hauler, location_id).get(location_id)
    if not rows:
        raise NotFound
    buyer = primary_characters_for_users([hauler.id]).get(hauler.id)
    if buyer is None:
        raise Refused("Pick a main character first: contracts go to it.")
    now = timezone.now()
    by_pilot: dict[int, list[Lot]] = defaultdict(list)
    for lot in rows:
        by_pilot[lot.user_id].append(lot)
    # Nobody hears of an offer that can't pay for any of their ships.
    reachable = _reachable(
        {
            user_id
            for user_id, theirs in by_pilot.items()
            if _cheapest(theirs, percent) <= budget
        }
    )
    with transaction.atomic():
        # Two presses make one offer, and two haulers at once can't both
        # reach a pilot who has room for one. In order, so that they can't
        # wait for each other.
        user_ids = {pilot.id for pilot in reachable}
        list(
            User.objects.select_for_update()
            .filter(id__in=user_ids | {hauler.id})
            .order_by("id")
            .values_list("id", flat=True)
        )
        mine = ExportOffer.objects.filter(hauler=hauler)
        still_open = mine.filter(stopped_at__isnull=True, until__gt=now)
        if still_open.filter(location_id=location_id).exists():
            raise Refused("You already have an offer at this station.")
        if still_open.count() >= OPEN_OFFERS:
            raise Refused(
                f"You have {OPEN_OFFERS} offers open. Stop one first."
            )
        if (
            mine.filter(created_at__gte=now - timedelta(days=1)).count()
            >= OFFERS_A_DAY
        ):
            raise Refused(
                f"That was {OFFERS_A_DAY} offers today. Try again tomorrow."
            )
        pilots = _with_room(reachable)
        if not pilots:
            raise Refused(
                "Nobody there can get an offer this week. Try another station."
            )
        offer = ExportOffer.objects.create(
            hauler=hauler,
            buyer=buyer,
            location_id=location_id,
            percent=percent,
            budget=budget,
            until=now + OFFER_LASTS,
        )
        ExportInvite.objects.bulk_create(
            ExportInvite(offer=offer, pilot=pilot) for pilot in pilots
        )
        record(
            hauler,
            AssetsRecord.Action.ASKED,
            f"Offered {percent}% of Jita to pilots at one station "
            f"(offer {offer.pk})",
        )
    notify_users(
        pilots,
        EXPORT_OFFER_KEY,
        {
            "buyer": buyer.character_name,
            "percent": percent,
            "until": day(offer.until),
            # Each pilot's own, below.
            "isk": "",
            "ships": 0,
        },
        stagger_rate_limited_channels=True,
        user_contexts={
            pilot.id: _worth_to(pilot, rows, percent, budget)
            for pilot in pilots
        },
    )
    return offer


def is_open(offer: ExportOffer) -> bool:
    return offer.stopped_at is None and offer.until > timezone.now()


def offer_of(hauler, offer_id: int) -> ExportOffer:
    """The hauler's own offer. Somebody else's isn't there."""
    offer = (
        ExportOffer.objects.select_related("buyer")
        .filter(pk=offer_id, hauler=hauler)
        .first()
    )
    if offer is None:
        raise NotFound
    return offer


def offers_of(hauler):
    """Open, or with contracts that may still come."""
    return ExportOffer.objects.filter(
        hauler=hauler, until__gt=timezone.now() - ExportOffer.YES_LASTS
    ).select_related("buyer")


def stop_offer(hauler, offer_id: int) -> None:
    """Nobody else can say yes. Who did can still make their contract."""
    ExportOffer.objects.filter(
        pk=offer_of(hauler, offer_id).pk, stopped_at__isnull=True
    ).update(stopped_at=timezone.now())


Sale = tuple[ExportContract, Standing]


def sales(invites) -> list[Sale]:
    """The contracts of these invites, with how each stands in game. The
    ones never made in time are left out."""
    rows = list(
        ExportContract.objects.filter(
            invite__in=invites, invite__accepted_at__isnull=False
        )
        .select_related(
            "invite__offer__buyer", "invite__offer__hauler", "character"
        )
        .prefetch_related("ships")
        .order_by("invite__accepted_at", "pk")
    )
    standings = contract_standings(rows)
    return [
        (row, standings[row.pk])
        for row in rows
        if standings[row.pk].state != LAPSED
    ]


def _with_us(found: list[Sale]) -> set[int]:
    """The contracts of pilots who are still with us, main and seller."""
    mains = primary_characters_for_users(
        {row.invite.pilot_id for row, _ in found}
    )
    return {
        row.pk
        for row, _ in found
        if (main := mains.get(row.invite.pilot_id))
        and main.alliance_id in FL33T_MEMBER_ALLIANCE_IDS
        and row.character.alliance_id in FL33T_MEMBER_ALLIANCE_IDS
    }


def offer_sales(offers: Iterable[ExportOffer]) -> dict[int, list[Sale]]:
    """Offer -> what pilots who are still with us sell for it."""
    found = sales(ExportInvite.objects.filter(offer__in=list(offers)))
    with_us = _with_us(found)
    out: dict[int, list[Sale]] = defaultdict(list)
    for sale in found:
        if sale[0].pk in with_us:
            out[sale[0].invite.offer_id].append(sale)
    return out


def isk_left(offers: Iterable[ExportOffer]) -> dict[int, int]:
    """Offer -> what is left of its budget. A yes of somebody who left holds
    nothing back, unless their contract is there."""
    offers = list(offers)
    found = sales(ExportInvite.objects.filter(offer__in=offers))
    with_us = _with_us(found)
    left = {offer.pk: offer.budget for offer in offers}
    for row, standing in found:
        if row.pk in with_us or standing.state != SAID_YES:
            left[row.invite.offer_id] -= row.price
    return left


@dataclass(frozen=True)
class MyOffer:
    """An offer as its pilot sees it."""

    invite: ExportInvite
    ships: tuple[Lot, ...]

    @property
    def offer(self) -> ExportOffer:
        return self.invite.offer

    @property
    def isk(self) -> int:
        return sum(price(lot, self.offer.percent) for lot in self.ships)


def _open_invites(user):
    return ExportInvite.objects.filter(
        pilot=user,
        accepted_at__isnull=True,
        offer__stopped_at__isnull=True,
        offer__until__gt=timezone.now(),
    )


def my_sales(user) -> list[Sale]:
    """What the pilot said yes to. A contract they haven't made yet is off
    once the hauler has lost the role."""
    found = sales(
        ExportInvite.objects.filter(pilot=user, accepted_at__isnull=False)
    )
    haulers = {
        row.invite.offer.hauler
        for row, standing in found
        if standing.state == SAID_YES
    }
    gone = {hauler.id for hauler in haulers if not is_hauler(hauler)}
    return [
        (row, standing)
        for row, standing in found
        if standing.state != SAID_YES or row.invite.offer.hauler_id not in gone
    ]


def selling_at(found: list[Sale]) -> set[int]:
    """Where the ships we list may be sold already. Bought ones stay on the
    list until the seller's assets are read again."""
    read = dict(
        EveCharacterSyncState.objects.filter(
            character__in={row.character for row, _ in found},
            section="assets",
        ).values_list("character_id", "synced_at")
    )
    return {
        row.invite.offer.location_id
        for row, standing in found
        if standing.state != BOUGHT
        or read.get(row.character_id) is None
        or read[row.character_id] < standing.bought_at + ASSETS_LAG
    }


def my_offers(user, taken: set[int]) -> dict[int, MyOffer]:
    """Location -> the best offer there that can still pay for something.
    None where they sell already."""
    if not in_alliance(user):
        return {}
    invites = [
        invite
        for invite in _open_invites(user).select_related(
            "offer__buyer", "offer__hauler"
        )
        if invite.offer.location_id not in taken
        and is_hauler(invite.offer.hauler)
    ]
    if not invites:
        return {}
    by_place: dict[int, list[Lot]] = defaultdict(list)
    for lot in lots(user.id):
        by_place[lot.location_id].append(lot)
    left = isk_left(invite.offer for invite in invites)
    out: dict[int, MyOffer] = {}
    for invite in sorted(
        invites, key=lambda row: (row.offer.percent, row.offer_id)
    ):
        rows = by_place.get(invite.offer.location_id)
        if rows and left[invite.offer_id] >= _cheapest(
            rows, invite.offer.percent
        ):
            out[invite.offer.location_id] = MyOffer(invite, tuple(rows))
    return out


def accept(user, offer_id: int, type_ids: set[int]) -> list[Sale]:
    """Say yes with the ticked kinds, and get the contracts to make.
    Everything is looked up again: the browser sends only what was ticked."""
    if not in_alliance(user):
        raise NotFound
    with transaction.atomic():
        # The pilot's row, so that two offers can't sell the same ships, then
        # the offer's, so that two pilots can't both have the last ISK.
        User.objects.select_for_update().get(pk=user.pk)
        invite = _open_invites(user).filter(offer_id=offer_id).first()
        if invite is None:
            raise NotFound
        offer = ExportOffer.objects.select_for_update().get(pk=offer_id)
        if not is_open(offer) or not is_hauler(offer.hauler):
            raise NotFound
        if offer.location_id in selling_at(my_sales(user)):
            raise NotFound
        ticked = [
            lot
            for lot in lots(user.id, offer.location_id)
            if lot.type_id in type_ids
        ]
        if not ticked or {lot.type_id for lot in ticked} != type_ids:
            raise NotFound
        left = isk_left([offer])[offer.pk]
        if sum(price(lot, offer.percent) for lot in ticked) > left:
            raise Refused(
                f"The buyer has {max(left, 0):,} ISK left. Untick some ships."
                if left > 0
                else "The buyer has spent all their ISK."
            )
        invite.accepted_at = timezone.now()
        invite.save(update_fields=["accepted_at"])
        _make_contracts(invite, ticked, offer.percent)
    return sales(ExportInvite.objects.filter(pk=invite.pk))


def _make_contracts(
    invite: ExportInvite, ticked: list[Lot], percent: int
) -> None:
    """One for each character: a contract holds one character's ships."""
    by_character: dict[int, list[Lot]] = defaultdict(list)
    for lot in ticked:
        by_character[lot.character_id].append(lot)
    characters = {
        character.character_id: character
        for character in EveCharacter.objects.filter(
            character_id__in=by_character
        )
    }
    for character_id, rows in by_character.items():
        contract = ExportContract.objects.create(
            invite=invite,
            character=characters[character_id],
            price=sum(price(lot, percent) for lot in rows),
        )
        ExportContractShip.objects.bulk_create(
            ExportContractShip(
                contract=contract,
                type_id=lot.type_id,
                type_name=lot.type_name,
                count=lot.count,
            )
            for lot in rows
        )
