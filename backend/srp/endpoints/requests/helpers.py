from django.contrib.auth.models import User
from django.db.models import Q, QuerySet

from eveonline.helpers.characters import user_primary_character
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


def is_srp_processor(user: User) -> bool:
    return can_use_feature(user, "srp.process")


def created_fleet_ids(user: User) -> set[int]:
    """The fleets this user created (an FC acts only on these)."""
    if not getattr(user, "pk", None):
        return set()
    return set(
        EveFleet.objects.filter(created_by_id=user.pk).values_list(
            "id", flat=True
        )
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


def _primary_name(user: User | None) -> str | None:
    if user is None:
        return None
    character = user_primary_character(user)
    return character.character_name if character else None


def reimbursement_to_response(
    r: EveFleetShipReimbursement, viewer: User | None = None
) -> dict:
    """The request as the API shows it.

    With a viewer, the response also says whether they may reject it, and a
    processor sees who rejected or reversed it (FLT-64). The reason and date
    are shown to everyone who can see the request, the pilot included.
    """
    is_processor = viewer is not None and is_srp_processor(viewer)
    can_deny = (
        viewer is not None
        and r.status == "pending"
        and can_fleet_deny(viewer, r)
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
        "denied_by_name": _primary_name(r.denied_by) if is_processor else None,
        "denial_reversed_at": r.denial_reversed_at,
        "denial_reversed_by_name": (
            _primary_name(r.denial_reversed_by) if is_processor else None
        ),
        "can_deny": bool(can_deny),
    }
