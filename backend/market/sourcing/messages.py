"""The direct messages about sourcing claims."""

from __future__ import annotations

from app.links import site_url
from market.models import SourcingClaim
from notifications.service import notify_users

KIND = "market.sourcing"
URL = "/market/fitting_orders/sourcing/"
Status = SourcingClaim.Status
Problem = SourcingClaim.Problem

WRONG = {
    Problem.MIXED: "It holds other items too. Make one contract for each "
    "item you claimed.",
    Problem.PRICE: "It asks for more than we agreed.",
    Problem.WANTS: "It asks for items in return.",
    Problem.PLACE: "The items aren't in Jita 4-4.",
    Problem.AMOUNT: "It holds more than you claimed.",
}


def day(moment) -> str:
    """ "Dec 27"."""
    return f"{moment:%b} {moment.day}"


def _what(claim: SourcingClaim) -> str:
    return f"{claim.quantity} {claim.item.eve_type.name}"


def _send(claim: SourcingClaim, title: str, body: str, key: str) -> None:
    if claim.pilot is None:
        return
    notify_users(
        [claim.pilot],
        KIND,
        {
            "title": title,
            "body": body,
            "button": "See your items",
            "url": site_url(URL),
        },
        idempotency_key=f"sourcing:{claim.pk}:{key}",
    )


def remind_start(claim: SourcingClaim) -> None:
    _send(
        claim,
        f"Put your buy order up by {day(claim.start_by)}",
        f"You claimed {_what(claim)}. If we don't see a buy order or a "
        f"purchase by {day(claim.start_by)}, the claim ends and others can "
        "take it.",
        "start",
    )


def remind_due(claim: SourcingClaim, missing: int) -> None:
    _send(
        claim,
        f"Contract your items by {day(claim.due_at)}",
        f"We still need {missing} {claim.item.eve_type.name} from you. We "
        f"only promise to buy what arrives by {day(claim.due_at)}.",
        "due",
    )


def tell_ended(claim: SourcingClaim) -> None:
    reasons = {
        Status.NOT_STARTED: "We saw no buy order or purchase by "
        f"{day(claim.start_by)}.",
        Status.LATE: "No contract we could accept arrived by "
        f"{day(claim.due_at)}.",
        Status.STOPPED: "The pilot who was buying them left. Sorry about "
        "that.",
    }
    _send(
        claim,
        "Your claim ended",
        f"You had claimed {_what(claim)}. {reasons[claim.status]}",
        "ended",
    )


def tell_rest_ended(claim: SourcingClaim, dropped: int) -> None:
    """After the claim was cut to what is on a contract."""
    name = claim.item.eve_type.name
    _send(
        claim,
        "Part of your claim ended",
        f"We buy the {claim.quantity} {name} on your contract. The other "
        f"{dropped} didn't arrive by {day(claim.due_at)}, so don't buy more "
        "for us.",
        "rest",
    )


def tell_send_again(claim: SourcingClaim, contract_id: int) -> None:
    _send(
        claim,
        "Please send your contract again",
        f"Your contract for {claim.item.eve_type.name} wasn't accepted. We "
        f"still buy them: send a new one by {day(claim.due_at)}.",
        f"again:{contract_id}",
    )


def tell_problem(claim: SourcingClaim, contract_id: int) -> None:
    _send(
        claim,
        "Your contract isn't right",
        f"This is about {_what(claim)}. {WRONG[claim.problem]}",
        f"problem:{contract_id}:{claim.problem}",
    )
