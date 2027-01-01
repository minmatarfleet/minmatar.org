from dataclasses import dataclass
from typing import Iterable

from django.contrib.auth.models import User
from django.db.models import Q, QuerySet

from eveonline.helpers.characters.identity import primary_characters_for_users
from fleets.models import EveFleet
from groups.helpers.feature_access import can_use_feature
from srp.models import EveFleetShipReimbursement


def duplicate_kill(details) -> bool:
    return (
        EveFleetShipReimbursement.objects.filter(
            killmail_id=details.killmail_id
        )
        .exclude(status="rejected")
        .exclude(status="withdrawn")
        .exists()
    )


FLEET_DENY_FEATURE = "srp.fleet_deny"
OWN_REQUEST_DETAIL = "You cannot decide your own request"


def already(what: str, by: User | None) -> str:
    """ "Already approved by Ayla Ren", without the name when we don't know."""
    character = (
        primary_characters_for_users([by.pk]).get(by.pk) if by else None
    )
    if character is None:
        return f"Already {what}"
    return f"Already {what} by {character.character_name}"


def is_srp_processor(user: User) -> bool:
    return can_use_feature(user, "srp.process")


def created_fleet_ids(user: User, among: Iterable[int]) -> frozenset[int]:
    """Which of the fleets ``among`` this user created (an FC acts only on
    these). Only those ids are looked up, never every fleet they ever made."""
    among = set(among)
    if not among or not getattr(user, "pk", None):
        return frozenset()
    return frozenset(
        EveFleet.objects.filter(
            created_by_id=user.pk, id__in=among
        ).values_list("id", flat=True)
    )


def can_fleet_review(user: User, fleet_id: int | None) -> bool:
    """FLT-60: may this user see every SRP request on this fleet?

    Needs the srp.fleet_deny feature *and* to have created the fleet.
    """
    if not fleet_id or not getattr(user, "pk", None):
        return False
    if not EveFleet.objects.filter(
        id=fleet_id, created_by_id=user.pk
    ).exists():
        return False
    return can_use_feature(user, FLEET_DENY_FEATURE)


def can_review_fleet_requests(user: User, fleet_id: int | None) -> bool:
    """Whether the list for this fleet is the whole fleet's, not just theirs."""
    if not fleet_id:
        return False
    return is_srp_processor(user) or can_fleet_review(user, fleet_id)


def can_fleet_deny(
    user: User, reimbursement: EveFleetShipReimbursement
) -> bool:
    """FLT-61: may this user reject this request as the fleet's FC?"""
    return can_fleet_review(user, reimbursement.fleet_id)


def can_update(user: User, reimbursement: EveFleetShipReimbursement) -> bool:
    if reimbursement.user == user:
        return True
    if is_srp_processor(user):
        return True
    return can_fleet_deny(user, reimbursement)


def can_view_request(
    user: User, reimbursement: EveFleetShipReimbursement
) -> bool:
    """Same rule as legacy list: owner or staff with change permission."""
    return can_update(user, reimbursement)


def visible_reimbursements_qs(
    user: User,
    *,
    fleet_id: int | None = None,
    status: str | None = None,
    user_id: int | None = None,
) -> QuerySet[EveFleetShipReimbursement]:
    qs = EveFleetShipReimbursement.objects.select_related(
        "fleet", "combat_log"
    )
    if status:
        qs = qs.filter(status=status)
    if fleet_id is not None:
        qs = qs.filter(fleet_id=fleet_id)
    if user_id is not None:
        qs = qs.filter(user_id=user_id)
    if is_srp_processor(user):
        return qs
    # An FC filtering by a fleet they created sees all its requests (FLT-60).
    if can_fleet_review(user, fleet_id):
        return qs
    return qs.filter(Q(user_id=user.id))


@dataclass(frozen=True)
class ViewerContext:
    """What a list needs to know about the viewer, worked out once.

    ``reimbursement_to_response`` is called per row; the processor check,
    the fleet-deny rule and the names of who rejected a request are the same
    queries for every row, so they are done here for the whole page.
    """

    viewer: User
    is_processor: bool
    deny_fleet_ids: frozenset[int]
    names: dict[int, str]


def viewer_context(
    viewer: User, rows: Iterable[EveFleetShipReimbursement]
) -> ViewerContext:
    """The viewer's rights over ``rows``, in a constant number of queries."""
    rows = list(rows)
    is_processor = is_srp_processor(viewer)
    deny_ids: frozenset[int] = frozenset()
    if can_use_feature(viewer, FLEET_DENY_FEATURE):
        deny_ids = created_fleet_ids(
            viewer, among={r.fleet_id for r in rows if r.fleet_id}
        )
    names: dict[int, str] = {}
    if is_processor:
        user_ids = {
            user_id
            for r in rows
            for user_id in (
                r.denied_by_id,
                r.denial_reversed_by_id,
                r.approved_by_id,
                r.paid_by_id,
            )
            if user_id
        }
        names = {
            user_id: character.character_name
            for user_id, character in primary_characters_for_users(
                user_ids
            ).items()
        }
    return ViewerContext(viewer, is_processor, deny_ids, names)


def reimbursement_to_response(
    r: EveFleetShipReimbursement,
    viewer: User | None = None,
    context: ViewerContext | None = None,
) -> dict:
    """The request as the API shows it.

    With a viewer, the response also says whether they may reject it, and a
    processor sees who rejected or reversed it (FLT-64). The reason and date
    are shown to everyone who can see the request, the pilot included.
    A list passes one ``viewer_context`` for all its rows; without it the
    context is built for this row alone.
    """
    if viewer is not None and context is None:
        context = viewer_context(viewer, [r])
    is_processor = context is not None and context.is_processor
    can_deny = (
        context is not None
        and r.status == "pending"
        and r.paid_at is None
        and r.fleet_id in context.deny_fleet_ids
    )
    return {
        "id": r.id,
        "fleet_id": r.fleet_id,
        "external_killmail_link": r.external_killmail_link,
        "status": r.status,
        "character_id": r.character_id,
        "character_name": r.character_name,
        "primary_character_id": r.primary_character_id,
        "primary_character_name": r.primary_character_name,
        "ship_type_id": r.ship_type_id,
        "ship_name": r.ship_name,
        "killmail_id": r.killmail_id,
        "amount": r.amount,
        "is_corp_ship": r.is_corp_ship,
        "corp_id": r.corp_id,
        "category": r.category,
        "comments": r.comments,
        "combat_log_id": (r.combat_log.id if r.combat_log else None),
        "not_tracked_in_fleet": r.not_tracked_in_fleet,
        "fleet_start_time": (r.fleet.start_time if r.fleet_id else None),
        "denial_reason": r.denial_reason or None,
        "denied_at": r.denied_at,
        "denied_by_name": (
            context.names.get(r.denied_by_id) if is_processor else None
        ),
        "denial_reversed_at": r.denial_reversed_at,
        "denial_reversed_by_name": (
            context.names.get(r.denial_reversed_by_id)
            if is_processor
            else None
        ),
        "approved_at": r.approved_at,
        "approved_by_name": (
            context.names.get(r.approved_by_id) if is_processor else None
        ),
        "paid_at": r.paid_at,
        "paid_by_name": (
            context.names.get(r.paid_by_id) if is_processor else None
        ),
        "can_deny": bool(can_deny),
        "killmail_time": r.killmail_time,
        "solar_system_name": r.solar_system_name,
        "fit_check": r.fit_check,
    }
