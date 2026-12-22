"""Tax changes pilots suggest for a structure, approved by a manager.

A ship scan can't show a structure's taxes or the system's faction warfare
bonus, so pilots report them. Nothing changes until a manager approves it;
then the industry planner costs with it."""

from typing import List, Optional

from django.db import transaction
from django.utils import timezone

from eveonline.helpers.characters.identity import primary_characters_for_users
from eveonline.models import EveLocation
from industry.helpers import reported_facilities as planner
from industry.models import IndustrySystemCostBonus

from . import locations as svc
from .models import LocationTaxRequest

FIELDS = ("facility_tax", "reprocessing_tax", "system_cost_bonus")
LABELS = {
    "facility_tax": "facility tax",
    "reprocessing_tax": "reprocessing tax",
    "system_cost_bonus": "faction warfare bonus",
}


class TaxRequestError(Exception):
    pass


def percent(value: float) -> str:
    """0.0075 -> "0.75%", -0.5 -> "-50%"."""
    return f"{round(value * 100, 4):g}%"


def takes_requests(location: EveLocation) -> bool:
    """Only structures the planner costs jobs in have taxes to report."""
    return location.is_structure and planner.is_industry_structure(location)


def current_values(location: EveLocation, system_cost_bonus: float) -> dict:
    """What the planner uses now; None is a tax nobody has set."""
    return {
        "facility_tax": location.industry_facility_tax,
        "reprocessing_tax": location.reprocessing_tax,
        "system_cost_bonus": system_cost_bonus,
    }


def _system_bonus(location: EveLocation) -> float:
    system_id = int(location.solar_system_id)
    return planner.system_cost_bonuses([system_id]).get(system_id, 0.0)


def has_pending(user, location: EveLocation) -> bool:
    return LocationTaxRequest.objects.filter(
        location=location,
        submitted_by=user,
        status=LocationTaxRequest.STATUS_PENDING,
    ).exists()


@transaction.atomic
def submit(
    user, location: EveLocation, values: dict, note: str = ""
) -> LocationTaxRequest:
    """Queue the values that differ from the current ones for a manager."""
    # The lock makes a double click wait, so the second one sees the first.
    location = (
        EveLocation.objects.select_for_update().filter(pk=location.pk).first()
    )
    if location is None:
        raise TaxRequestError("This structure was retired.")
    if not takes_requests(location):
        raise TaxRequestError("This location has no industry taxes.")
    if has_pending(user, location):
        raise TaxRequestError(
            "Your last tax change here is still waiting for approval."
        )
    now = current_values(location, _system_bonus(location))
    changed = {
        name: values[name]
        for name in FIELDS
        if values.get(name) is not None and values[name] != now[name]
    }
    if not changed:
        raise TaxRequestError("These are already the taxes on the site.")
    return LocationTaxRequest.objects.create(
        location=location,
        submitted_by=user,
        note=note.strip()[:255],
        **changed,
    )


def _decide(request_id: int, user, status: str) -> LocationTaxRequest:
    """Lock a pending request and stamp the decision (saved by the caller's
    transaction)."""
    row = (
        LocationTaxRequest.objects.select_for_update()
        .filter(pk=request_id)
        .first()
    )
    if row is None:
        raise LocationTaxRequest.DoesNotExist
    if row.status != LocationTaxRequest.STATUS_PENDING:
        raise TaxRequestError("This tax change was already decided.")
    row.status = status
    row.decided_by = user
    row.decided_at = timezone.now()
    row.save(update_fields=["status", "decided_by", "decided_at"])
    return row


@transaction.atomic
def approve(request_id: int, user) -> LocationTaxRequest:
    row = _decide(request_id, user, LocationTaxRequest.STATUS_APPROVED)
    location = (
        EveLocation.objects.select_for_update()
        .filter(pk=row.location_id)
        .first()
    )
    if location is None:
        raise TaxRequestError("This structure was retired.")
    before = current_values(location, _system_bonus(location))
    after = {
        name: getattr(row, name)
        for name in FIELDS
        if getattr(row, name) is not None
    }
    if "facility_tax" in after:
        location.industry_facility_tax = after["facility_tax"]
    if "reprocessing_tax" in after:
        location.reprocessing_tax = after["reprocessing_tax"]
    location.save(
        update_fields=[
            "industry_facility_tax",
            "reprocessing_tax",
            "updated_at",
        ]
    )
    if "system_cost_bonus" in after:
        IndustrySystemCostBonus.objects.update_or_create(
            solar_system_id=location.solar_system_id,
            defaults={
                "solar_system_name": location.solar_system_name,
                "system_cost_bonus": after["system_cost_bonus"],
            },
        )
    details = {"from": {name: before[name] for name in after}, "to": after}
    changes = ", ".join(
        f"{LABELS[name]} to {percent(value)}" for name, value in after.items()
    )
    svc.record_change(
        location, row.submitted_by, "taxes", f"changed the {changes}", details
    )
    svc.record_change(location, user, "approved", "approved the tax change")
    return row


@transaction.atomic
def decline(request_id: int, user) -> LocationTaxRequest:
    return _decide(request_id, user, LocationTaxRequest.STATUS_DECLINED)


def serialize(rows: List[LocationTaxRequest]) -> List[dict]:
    """Requests with the values they would replace, in a fixed number of
    queries."""
    bonuses = planner.system_cost_bonuses(
        row.location.solar_system_id for row in rows
    )
    pilots = primary_characters_for_users(
        {row.submitted_by_id for row in rows if row.submitted_by_id}
    )
    return [
        _row(
            row,
            bonuses.get(int(row.location.solar_system_id), 0.0),
            pilots.get(row.submitted_by_id),
        )
        for row in rows
    ]


def _row(row: LocationTaxRequest, bonus: float, pilot) -> dict:
    now = current_values(row.location, bonus)
    return {
        "id": row.id,
        "location_id": row.location_id,
        "location_name": row.location.location_name,
        "solar_system_name": row.location.solar_system_name,
        "changes": [
            {"field": name, "current": now[name], "proposed": proposed}
            for name in FIELDS
            if (proposed := getattr(row, name)) is not None
        ],
        "note": row.note,
        "status": row.status,
        "submitted_by": _submitter(row, pilot),
        "created_at": row.created_at,
    }


def _submitter(row: LocationTaxRequest, pilot) -> str:
    if pilot is not None:
        return pilot.character_name
    return row.submitted_by.username if row.submitted_by else ""


def pending() -> List[dict]:
    return serialize(
        list(
            LocationTaxRequest.objects.filter(
                status=LocationTaxRequest.STATUS_PENDING,
                # A retired structure has nothing left to change.
                location__deleted__isnull=True,
            )
            .select_related("location", "submitted_by")
            .order_by("created_at", "id")
        )
    )


def one(request_id: int) -> Optional[dict]:
    row = (
        LocationTaxRequest.objects.select_related("location", "submitted_by")
        .filter(pk=request_id)
        .first()
    )
    return serialize([row])[0] if row else None
