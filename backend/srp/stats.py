"""ISK SRP has approved and rejected: per fleet role, and per pilot."""

from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Exists, OuterRef, Q, Sum
from django.utils import timezone

from eveonline.models import EveCharacter
from srp.coverage import covered_percent
from srp.fleet_roles import SrpFleetRole, program_role
from srp.helpers import latest_program_amounts
from srp.models import EveFleetShipReimbursement, ShipReimbursementProgram

RECENT = timedelta(days=90)
# With fewer pilots an average says what one of them was paid.
MIN_PILOTS = 5

APPROVED = Q(status="approved")
REJECTED = Q(status="rejected")


def _periods() -> dict:
    """The decided claims of each period, by when they were submitted.

    A loss that was rejected, submitted again and approved is an approved one.
    """
    approved_later = EveFleetShipReimbursement.objects.filter(
        APPROVED, killmail_id=OuterRef("killmail_id")
    )
    claims = EveFleetShipReimbursement.objects.filter(
        APPROVED | (REJECTED & ~Exists(approved_later))
    )
    return {
        "recent": claims.filter(created_at__gte=timezone.now() - RECENT),
        "all_time": claims,
    }


def _by_ship(claims) -> dict[int, dict]:
    return {
        row["ship_type_id"]: {
            "approved": row["approved"] or 0,
            "rejected": row["rejected"] or 0,
        }
        for row in claims.values("ship_type_id")
        .annotate(
            approved=Sum("amount", filter=APPROVED),
            rejected=Sum("amount", filter=REJECTED),
        )
        .order_by()
    }


def role_cards() -> list[dict]:
    """The fleet roles SRP pays for, each with its ships, highest pay first."""
    amounts = latest_program_amounts()
    ships = defaultdict(list)
    for program in ShipReimbursementProgram.objects.select_related(
        "eve_type__eve_group"
    ):
        latest = amounts.get(program.eve_type_id)
        if latest is None or latest.srp_value <= 0:
            continue
        ships[program_role(program)].append(
            {
                "type_id": program.eve_type_id,
                "name": program.eve_type.name,
                "amount": latest.srp_value,
                "covered_percent": covered_percent(
                    latest.srp_value, program.typical_value
                ),
            }
        )
    isk = {period: _by_ship(claims) for period, claims in _periods().items()}

    cards = []
    for role in SrpFleetRole:
        if not ships[role]:
            continue
        type_ids = [ship["type_id"] for ship in ships[role]]
        shares = [
            ship["covered_percent"]
            for ship in ships[role]
            if ship["covered_percent"]
        ]
        cards.append(
            {
                "role": role,
                "covered_percent": (
                    5 * round(sum(shares) / len(shares) / 5)
                    if shares
                    else None
                ),
                "ships": sorted(
                    ships[role],
                    key=lambda ship: (-ship["amount"], ship["name"]),
                ),
                **{
                    period: {
                        key: sum(
                            by_ship.get(type_id, {}).get(key, 0)
                            for type_id in type_ids
                        )
                        for key in ("approved", "rejected")
                    }
                    for period, by_ship in isk.items()
                },
            }
        )
    return cards


def _by_pilot(claims) -> dict:
    """Decided claims per pilot, whichever character flew. Claims from before
    accounts were kept on them are matched by main character."""
    rows = list(
        claims.values("user_id", "primary_character_id")
        .annotate(
            paid=Sum("amount", filter=APPROVED),
            approved=Count("id", filter=APPROVED),
            rejected=Count("id", filter=REJECTED),
        )
        .order_by()
    )
    owners = dict(
        EveCharacter.objects.filter(
            character_id__in={
                row["primary_character_id"]
                for row in rows
                if row["user_id"] is None
            },
            user__isnull=False,
        ).values_list("character_id", "user_id")
    )
    pilots: dict = defaultdict(
        lambda: {"paid": 0, "approved": 0, "rejected": 0}
    )
    for row in rows:
        character_id = row["primary_character_id"]
        user_id = row["user_id"] or owners.get(character_id)
        pilot = pilots[user_id or ("character", character_id)]
        for key in pilot:
            pilot[key] += row[key] or 0
    return pilots


def pilot_totals(user) -> dict[str, dict]:
    """What SRP paid a pilot in each period, beside the average pilot."""
    totals = {}
    for period, claims in _periods().items():
        pilots = _by_pilot(claims)
        mine = pilots.pop(user.pk, {"paid": 0, "approved": 0, "rejected": 0})
        has_claims = bool(mine["approved"] or mine["rejected"])
        paid = [pilot["paid"] for pilot in pilots.values()]
        everyone = paid + ([mine["paid"]] if has_claims else [])
        enough = len(everyone) >= MIN_PILOTS
        totals[period] = {
            **mine,
            "average_paid": (
                sum(everyone) // len(everyone) if enough else None
            ),
            "more_than_percent": (
                100 * sum(other < mine["paid"] for other in paid) // len(paid)
                if enough and mine["paid"]
                else None
            ),
        }
    return totals
