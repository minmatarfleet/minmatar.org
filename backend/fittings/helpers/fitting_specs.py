"""Validation of EFT text and fitting inputs shared by every create/edit path.

Admin endpoints apply the result directly; proposals store it in a change
request. Both reject the same bad input, so a proposal that validates is one
an approver can apply.
"""

from django.core.exceptions import ValidationError
from eveuniverse.models import EveType

from fittings.eft import parse_eft_header
from fittings.helpers.change_request_api import (
    eft_ship_matches,
    unknown_eft_items,
)
from fittings.models import ChangeRequestStatus, EveFitting

# Ships and Upwell structures take a fit.
HULL_CATEGORY_IDS = (6, 65)
MAX_EFT_LENGTH = 20000
MAX_NAME_LENGTH = 120
MAX_DESCRIPTION_LENGTH = 5000
MAX_POD_LENGTH = 2000
MAX_NOTE_LENGTH = 1000
MAX_REFITS = 25
MAX_SUBSTITUTIONS = 100


class SpecError(ValueError):
    """The input is invalid; the message is safe to show the pilot."""


def with_header_name(eft: str, name: str | None) -> str:
    """Rewrite the EFT header to ``[Ship, name]`` when a name is given."""
    eft = (eft or "").strip()
    if name is None or not name.strip():
        return eft
    name = name.strip()
    if "\n" in name or "\r" in name:
        raise SpecError("The fitting name must be one line.")
    ship, _ = parse_eft_header(eft)
    if not ship:
        raise SpecError("EFT header must be [Ship, Name].")
    lines = eft.splitlines()
    lines[0] = f"[{ship}, {name}]"
    return "\n".join(lines)


def clean_tags(raw) -> list[str]:
    try:
        return EveFitting.coerce_tags(list(raw or []))
    except ValidationError as exc:
        raise SpecError("; ".join(exc.messages)) from exc


def _hull_type(ship_name: str) -> EveType:
    hull = EveType.objects.filter(
        name=ship_name, eve_group__eve_category_id__in=HULL_CATEGORY_IDS
    ).first()
    if hull is None:
        raise SpecError(f"Unknown ship or structure: {ship_name}.")
    return hull


def _eft_problem(eft: str) -> str | None:
    if not eft:
        return "EFT is required."
    if len(eft) > MAX_EFT_LENGTH:
        return "EFT is too long."
    if not parse_eft_header(eft)[1]:
        return "EFT header must include a fitting name: [Ship, Name]."
    unknown = unknown_eft_items(eft)
    if unknown:
        return "Unknown items: " + ", ".join(unknown)
    return None


def _name_taken(name: str, exclude_pk=None) -> bool:
    taken = EveFitting.objects.filter(name=name)
    if exclude_pk:
        taken = taken.exclude(pk=exclude_pk)
    return taken.exists()


def validate_new_fitting(
    eft: str, name: str | None = None, description: str = ""
) -> dict:
    """Validated values for a NEW fitting: eft, name, ship_id."""
    eft = with_header_name(eft, name)
    problem = _eft_problem(eft)
    if problem:
        raise SpecError(problem)
    if len(description or "") > MAX_DESCRIPTION_LENGTH:
        raise SpecError("Description is too long.")
    ship_name, fitting_name = parse_eft_header(eft)
    if len(fitting_name) > MAX_NAME_LENGTH:
        raise SpecError("The fitting name is too long.")
    hull = _hull_type(ship_name)
    if _name_taken(fitting_name):
        raise SpecError(f"A fitting named {fitting_name!r} already exists.")
    return {"eft_format": eft, "name": fitting_name, "ship_id": hull.id}


def validate_fitting_eft_edit(
    fitting: EveFitting, eft: str, name: str | None = None
) -> str:
    """The EFT for an edit: same hull, known items, a free name."""
    eft = with_header_name(eft, name)
    problem = _eft_problem(eft)
    if problem:
        raise SpecError(problem)
    if not eft_ship_matches(fitting, eft):
        raise SpecError("The EFT must be for the same ship hull.")
    derived = parse_eft_header(eft)[1]
    if len(derived) > MAX_NAME_LENGTH:
        raise SpecError("The fitting name is too long.")
    if _name_taken(derived, exclude_pk=fitting.pk):
        raise SpecError(f"A fitting named {derived!r} already exists.")
    return eft


def validate_refit_eft(fitting: EveFitting, eft: str) -> str:
    """A refit EFT: a named fit of the base fitting's hull."""
    eft = (eft or "").strip()
    problem = _eft_problem(eft)
    if problem:
        raise SpecError(problem)
    if not eft_ship_matches(fitting, eft):
        raise SpecError("The refit must be for the same ship hull.")
    return eft


def validate_text(value: str, label: str, limit: int) -> str:
    value = value or ""
    if len(value) > limit:
        raise SpecError(f"{label} is too long.")
    return value


def module_types(*type_ids: int) -> dict[int, EveType]:
    found = {t.id: t for t in EveType.objects.filter(id__in=type_ids)}
    missing = sorted(set(type_ids) - set(found))
    if missing:
        raise SpecError(f"Unknown module type: {missing[0]}.")
    return found


def never_approved(fitting: EveFitting) -> bool:
    """A soft-deleted row from a proposal that never went live."""
    requests = fitting.change_requests.filter(change_kind="fitting_create")
    return (
        requests.exists()
        and not requests.filter(status=ChangeRequestStatus.APPROVED).exists()
    )
