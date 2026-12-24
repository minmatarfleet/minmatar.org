"""What a price an assistant asks for has to pass (#3850): how far it moves
at once, how far it moved this week, and the evidence for it.

The limits are on Agent pilot sign-in settings. Checked in code, on the
preview, when it is confirmed and again when the draft is sent."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from freight.models import FreightContract
from market.helpers.pricing import baseline_book
from srp.models import EveFleetShipReimbursement
from eveonline.models import EveCharacterKillmail, EveLocation

from .models import AgentPilotSettings
from .refusals import EVIDENCE, PRICE_DRIFT, PRICE_STEP, RuleRefused
from .rules import PRICE_DRIFT_DAYS

MOST_EVIDENCE = 5
MOST_NAMED = 12
ON_THE_SITE = (
    "If the pilot needs more than that, a person does it on the site."
)


@dataclass(frozen=True)
class Price:
    """One price, and where it has been."""

    what: str
    now: float | None
    asked: float | None
    show: Callable[[float], str]
    # (old, new) of every change in the last week, by anyone.
    lately: list[tuple[float | None, float | None]] = field(
        default_factory=list
    )


def _step(old, new) -> float:
    """How far a price moves, in %. From nothing is a whole step."""
    if old == new:
        return 0
    if not old or new is None:
        return 100
    return abs(new - old) / abs(old) * 100


def _range(price: Price, percent: float) -> str:
    room = max(0, percent) / 100
    return (
        f"between {price.show(price.now * (1 - room))} and "
        f"{price.show(price.now * (1 + room))}"
    )


def check_price(price: Price) -> str:
    """The warning for the approver, or "" for a small step."""
    limits = AgentPilotSettings.get()
    if not price.now or price.asked is None:
        raise RuleRefused(
            PRICE_STEP,
            f"{price.what} is {price.show(price.now)} now. There is no price "
            "to compare the new one with, or it would be cleared.",
            "tell the pilot to set this one on the site.",
        )
    step = _step(price.now, price.asked)
    moved = sum(_step(old, new) for old, new in price.lately)
    left = min(limits.price_step_most, limits.price_drift_percent - moved)
    if step > limits.price_step_most:
        raise RuleRefused(
            PRICE_STEP,
            f"{price.what} is {price.show(price.now)} now. You asked for "
            f"{price.show(price.asked)}, a step of {step:.0f}%. The most is "
            f"{limits.price_step_most}%.",
            (
                f"the same call with a value {_range(price, left)}. "
                if left > 0
                else ""
            )
            + ON_THE_SITE,
        )
    if moved + step > limits.price_drift_percent:
        raise RuleRefused(
            PRICE_DRIFT,
            f"{price.what} moved {moved:.0f}% in {PRICE_DRIFT_DAYS} days, "
            f"every step added up, and this adds {step:.0f}%. The most is "
            f"{limits.price_drift_percent}%.",
            (
                f"the same call with a value {_range(price, left)}. "
                if left >= 1
                else "wait until the older changes are a week old. "
            )
            + ON_THE_SITE,
        )
    if step > limits.price_step_percent:
        return (
            f"A step of {step:.0f}%, more than the usual "
            f"{limits.price_step_percent}%"
        )
    return ""


# Evidence -----------------------------------------------------------------

EVIDENCE_PROPERTY = {
    "type": "string",
    "description": "What the new price rests on, by number, separated by "
    "commas: contract 123456, killmail 123456 or price 17887 (an item's "
    "type id). Needed for a price; a big step needs two, not both prices.",
    "maxLength": 300,
}


@dataclass(frozen=True)
class About:
    """What evidence for one change has to be about."""

    user: object
    # Freight: the places a contract runs between; None takes any contract.
    places: frozenset[int] | None = frozenset()
    # A killmail counts when this ship was lost.
    ship_type_id: int | None = None
    # Items whose market price speaks for it, with their names.
    items: dict[int, str] = field(default_factory=dict)
    # Other records that count: a kind's look-up, which answers what it says
    # about a number or None, and what the number is of.
    records: dict[str, tuple[Callable[[int], str | None], str]] = field(
        default_factory=dict
    )


def _record(kind: str, number: int, about: About) -> dict | None:
    if kind in about.records:
        said = about.records[kind][0](number)
        return {"text": said} if said else None
    return _KINDS[kind](number, about) if kind in _KINDS else None


def _contract(number: int, about: About) -> dict | None:
    if about.places is not None and not about.places:
        return None
    contract = (
        FreightContract.objects.visible_to(about.user)
        .filter(contract_id=number)
        .first()
    )
    if contract is None:
        return None
    ends = (contract.start_location_id, contract.end_location_id)
    if about.places is not None and set(ends) != set(about.places):
        return None
    names = dict(
        EveLocation.objects.filter(location_id__in=ends).values_list(
            "location_id", "short_name"
        )
    )
    lane = " → ".join(names.get(end) or "somewhere else" for end in ends)
    return {
        "text": f"Contract {number}, {lane}: {contract.volume or 0:,.0f} m³ "
        f"for {contract.reward or 0:,.0f} ISK, {contract.status}"
    }


def _killmail(number: int, about: About) -> dict | None:
    if about.ship_type_id is None:
        return None
    lost = (
        EveCharacterKillmail.objects.filter(
            pk=number, ship_type_id=about.ship_type_id
        ).exists()
        or EveFleetShipReimbursement.objects.filter(
            killmail_id=number, ship_type_id=about.ship_type_id
        ).exists()
    )
    if not lost:
        return None
    return {
        "text": f"Killmail {number}",
        "url": f"https://zkillboard.com/kill/{number}/",
    }


def _market_price(number: int, about: About) -> dict | None:
    if number not in about.items:
        return None
    row = baseline_book([number]).get(number)
    if row is None or not row.sell:
        return None
    return {"text": f"{about.items[number]} at Jita: {row.sell:,.0f} ISK"}


_KINDS = {
    "contract": _contract,
    "killmail": _killmail,
    "price": _market_price,
}


def _what_counts(about: About) -> str:
    kinds = []
    if about.places is None:
        kinds.append("contract and the number of a freight contract")
    elif about.places:
        kinds.append("contract and the number of one between these two places")
    if about.ship_type_id is not None:
        kinds.append("killmail and the number of a loss of this ship")
    if about.items:
        named = [f"{pk} {name}" for pk, name in about.items.items()]
        items = ", ".join(named[:MOST_NAMED])
        if len(named) > MOST_NAMED:
            items += f" and {len(named) - MOST_NAMED} more"
        kinds.append(f"price and a type id ({items})")
    kinds += [
        f"{kind} and {what}" for kind, (_, what) in about.records.items()
    ]
    return "; ".join(kinds)


def check_evidence(text: str, about: About, needed: int) -> list[dict]:
    """The evidence, looked up, or a refusal that says what would count."""
    following = f"the same call with evidence: {_what_counts(about)}."
    wanted: list[tuple[str, int]] = []
    for piece in re.split(r"[,;\n]+", text):
        piece = piece.strip()
        if not piece:
            continue
        match = re.fullmatch(
            r"(contract|killmail|price|order)\s*[:#]?\s*(\d{1,18})",
            piece,
            re.I,
        )
        if not match:
            raise RuleRefused(
                EVIDENCE, f"“{piece[:60]}” isn't evidence.", following
            )
        key = (match[1].lower(), int(match[2]))
        if key not in wanted:
            wanted.append(key)
    if len(wanted) > MOST_EVIDENCE:
        raise RuleRefused(
            EVIDENCE,
            f"That is {len(wanted)} pieces. The most is {MOST_EVIDENCE}.",
            "the same call with the best of them.",
        )
    prices = sum(kind == "price" for kind, _ in wanted)
    if 1 < needed <= len(wanted) == prices:
        raise RuleRefused(
            EVIDENCE,
            "A step this big can't rest on market prices alone.",
            following,
        )
    if len(wanted) < needed:
        raise RuleRefused(
            EVIDENCE,
            f"This price needs {needed} piece{'s' if needed > 1 else ''} of "
            f"evidence and you sent {len(wanted)}.",
            following,
        )
    found = []
    for kind, number in wanted:
        row = _record(kind, number, about)
        if row is None:
            raise RuleRefused(
                EVIDENCE,
                f"{kind.capitalize()} {number} doesn't exist, or is about "
                "something else.",
                following,
            )
        found.append(row)
    return found
