"""A pilot's losses in a fleet, and where each one's SRP claim stands."""

from datetime import datetime, timedelta

from django.db.models import Q
from django.utils import timezone

from eveonline.helpers.characters import user_characters
from eveonline.killmail_classes import CAPSULE_TYPE_IDS
from feed.helpers.fleet_kills import OUTCOME_LOSS, fleet_kill_report
from feed.models import FeedKillmail
from fleets.helpers.ally_fleets import srp_covered
from fleets.helpers.visibility import srp_candidate_fleets_q
from fleets.models import EveFleet
from srp.claim_window import CLAIM_WINDOW, claim_deadline, claim_expired
from srp.helpers import srp_program_amounts
from srp.models import EveFleetShipReimbursement

AVAILABLE = "available"
EXPIRED = "expired"
NOT_COVERED = "not_covered"

# The same slack the claim check gives around a tracked fleet
# (srp.helpers.select_fleet_instance_for_killmail).
BEFORE_START = timedelta(hours=1)
AFTER_END = timedelta(hours=2)


def _claims(rows: list[dict], fleet, user) -> dict[int, object]:
    """The latest claim per killmail: on these losses, or by this pilot for
    this fleet (a loss the feed didn't see)."""
    claims = EveFleetShipReimbursement.objects.filter(
        Q(killmail_id__in=[row["killmail_id"] for row in rows])
        | Q(fleet=fleet, user=user)
    ).exclude(status="withdrawn")
    return {claim.killmail_id: claim for claim in claims.order_by("id")}


def _claim_fields(claim) -> dict:
    return {
        "status": claim.status,
        "amount": claim.amount,
        "reason": claim.denial_reason if claim.status == "rejected" else "",
        "decided_at": {
            "approved": claim.approved_at,
            "rejected": claim.denied_at,
        }.get(claim.status),
        "filed": True,
    }


def fleet_losses(fleet, user) -> list[dict]:
    """Every ship the pilot's characters lost in this fleet, newest first."""
    if not srp_covered(fleet):
        return []
    character_ids = {c.character_id for c in user_characters(user)}
    rows = [
        row
        for row in fleet_kill_report(fleet)["killmails"]
        if row["outcome"] == OUTCOME_LOSS
        and not row["is_capsule"]
        and row["victim_character_id"] in character_ids
        and row["victim_ship_type_id"]
    ]
    claims = _claims(rows, fleet, user)
    amounts = srp_program_amounts({row["victim_ship_type_id"] for row in rows})

    losses = []
    for row in rows:
        lost_at = datetime.fromisoformat(row["killmail_time"])
        amount = amounts.get(row["victim_ship_type_id"], 0)
        claim = claims.pop(row["killmail_id"], None)
        losses.append(
            {
                "killmail_id": row["killmail_id"],
                "killmail_time": lost_at,
                "character_id": row["victim_character_id"],
                "character_name": row["victim_character_name"],
                "ship_type_id": row["victim_ship_type_id"],
                "ship_name": row["victim_ship_name"],
                "solar_system_name": row["solar_system_name"],
                "expires_at": claim_deadline(lost_at),
                "amount": amount,
                "reason": "",
                "decided_at": None,
                "filed": False,
                "status": (
                    NOT_COVERED
                    if not amount
                    else EXPIRED if claim_expired(lost_at) else AVAILABLE
                ),
                **(_claim_fields(claim) if claim else {}),
            }
        )
    for claim in claims.values():
        losses.append(
            {
                "killmail_id": claim.killmail_id,
                "killmail_time": claim.killmail_time,
                "character_id": claim.character_id,
                "character_name": claim.character_name,
                "ship_type_id": claim.ship_type_id,
                "ship_name": claim.ship_name,
                "solar_system_name": claim.solar_system_name,
                "expires_at": None,
                **_claim_fields(claim),
            }
        )
    return losses


def _fleets_at(times: list[datetime], character_ids, user):
    """Fleets these characters were tracked in around any of these moments."""
    around = Q(pk__in=[])
    for moment in times:
        around |= Q(
            evefleetinstance__start_time__lte=moment + BEFORE_START,
        ) & (
            Q(evefleetinstance__end_time__isnull=True)
            | Q(evefleetinstance__end_time__gte=moment - AFTER_END)
        )
    ids = (
        EveFleet.objects.filter(
            around,
            evefleetinstance__evefleetinstancemember__character_id__in=(
                character_ids
            ),
        )
        .values_list("id", flat=True)
        .distinct()
    )
    return EveFleet.objects.filter(
        srp_candidate_fleets_q(user), id__in=list(ids)
    ).distinct()


def claimable_losses(user) -> list[dict]:
    """The pilot's fleet losses SRP still pays for, first to expire first."""
    character_ids = [c.character_id for c in user_characters(user)]
    times = list(
        FeedKillmail.objects.filter(
            killmail_time__gte=timezone.now() - CLAIM_WINDOW,
            victim_character_id__in=character_ids,
        )
        .exclude(victim_ship_type_id__in=CAPSULE_TYPE_IDS)
        .order_by("killmail_time")
        .values_list("killmail_time", flat=True)
    )
    if not times:
        return []
    losses: dict[int, dict] = {}
    for fleet in _fleets_at(times, character_ids, user):
        for loss in fleet_losses(fleet, user):
            if loss["status"] == AVAILABLE:
                losses.setdefault(
                    loss["killmail_id"],
                    {
                        **loss,
                        "fleet_id": fleet.id,
                        "fleet_objective": fleet.objective or "",
                    },
                )
    return sorted(losses.values(), key=lambda loss: loss["expires_at"])
