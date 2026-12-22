"""Which capital of each class a doctrine wants first, and which next."""

from django.db import models
from eveuniverse.models import EveType


class CapitalOrder(models.TextChoices):
    PRIMARY = "primary", "Primary"
    SECONDARY = "secondary", "Secondary"


class CapitalClass(models.TextChoices):
    """The capital classes with a guide of their own."""

    DREAD = "dread", "Dreads"
    CARRIER = "carrier", "Carriers"
    FAX = "fax", "FAX"


CLASS_OF_GROUP = {
    "Dreadnought": CapitalClass.DREAD,
    "Lancer Dreadnought": CapitalClass.DREAD,
    "Carrier": CapitalClass.CARRIER,
    "Supercarrier": CapitalClass.CARRIER,
    "Force Auxiliary": CapitalClass.FAX,
}


def capital_classes(ship_ids) -> dict[int, CapitalClass]:
    """{hull type id: class}; other hulls are left out."""
    ship_ids = set(ship_ids)
    if not ship_ids:
        return {}
    return {
        type_id: CLASS_OF_GROUP[group]
        for type_id, group in EveType.objects.filter(
            id__in=ship_ids, eve_group__name__in=CLASS_OF_GROUP
        ).values_list("id", "eve_group__name")
    }
