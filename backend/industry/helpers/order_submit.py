"""Authorization helpers for creating industry manufacturing orders."""

from datetime import date

from django.db.models import Q
from django.utils import timezone

from eveonline.helpers.characters import user_characters
from eveonline.models import EveCorporation, EveLocation
from groups.helpers.feature_access import can_use_feature
from industry.models import IndustryProduct
from industry.models.product import Strategy

ORDER_SUBMIT_FEATURE = "industry.order.submit"
ORDER_SUBMIT_PRODUCED_FEATURE = "industry.order.submit.produced"

# Upper bounds for one order line. Well inside the database columns, so an
# out-of-range value is a 400 naming the line, never a 500. The supply team
# can tune them; the order form mirrors them as the inputs' max.
MAX_ORDER_LINE_QUANTITY = 10_000_000
MAX_ORDER_MARGIN_PERCENT = 1_000


def user_can_submit_orders_unrestricted(user) -> bool:
    """Tribe chiefs (and superusers) may create orders for any Eve type."""
    return can_use_feature(user, ORDER_SUBMIT_FEATURE)


def user_can_submit_produced_orders(user) -> bool:
    """Market members may create orders limited to produced catalog items."""
    return can_use_feature(user, ORDER_SUBMIT_PRODUCED_FEATURE)


def user_can_submit_orders(user) -> bool:
    return user_can_submit_orders_unrestricted(
        user
    ) or user_can_submit_produced_orders(user)


def user_must_submit_produced_only(user) -> bool:
    """True when the user may submit only produced catalog lines."""
    return user_can_submit_produced_orders(
        user
    ) and not user_can_submit_orders_unrestricted(user)


def order_submit_capabilities(user) -> dict[str, bool]:
    unrestricted = user_can_submit_orders_unrestricted(user)
    produced = user_can_submit_produced_orders(user)
    return {
        "can_submit": unrestricted or produced,
        "produced_only": produced and not unrestricted,
    }


def validate_produced_catalog_items(eve_type_ids: list[int]) -> list[int]:
    """
    Return type IDs that are not IndustryProduct with strategy=produced.

    Empty list means all IDs are valid produced catalog items.
    """
    if not eve_type_ids:
        return []
    produced_ids = set(
        IndustryProduct.objects.filter(
            eve_type_id__in=eve_type_ids,
            strategy=Strategy.PRODUCED,
        ).values_list("eve_type_id", flat=True)
    )
    return [tid for tid in eve_type_ids if tid not in produced_ids]


def validate_needed_by(needed_by: date) -> str | None:
    """
    Reject a needed_by in the past. Any date from today on is allowed; the
    order form warns when it is under two weeks away.

    Returns an error detail string, or None when valid.
    """
    if needed_by < timezone.localdate():
        return "Needed by can't be in the past."
    return None


def delivery_locations(user=None):
    """Where orders can deliver: the staging plus every location with
    Industry delivery on. The staging stays first, then by short name.

    With ``user``, only locations that pilot may see on the structure
    browser, and a campaign's deployment locations only for the alliance
    (as ``/api/structures/locations/stagings`` does)."""
    # pylint: disable=import-outside-toplevel
    from structures import locations as structure_locations

    queryset = (
        EveLocation.objects.all()
        if user is None
        else structure_locations.visible_locations(user)
    )
    if user is not None and not structure_locations.can_view_alliance(user):
        queryset = queryset.filter(deployment_campaign__isnull=True)
    return queryset.filter(
        Q(staging_active=True) | Q(industry_delivery=True)
    ).order_by("-staging_active", "-deployment_active", "short_name")


def resolve_staging_location(location_id: int | None):
    """
    Require a delivery EveLocation: the staging or an Industry delivery one.

    Returns (location, None) on success, or (None, error_detail).
    """
    if location_id is None:
        return None, "Delivery location is required."
    location = EveLocation.objects.filter(pk=location_id).first()
    if not location:
        return None, f"Location {location_id} not found."
    if not (location.staging_active or location.industry_delivery):
        return None, (
            "Delivery location must be the staging or a location with "
            "Industry delivery on."
        )
    return location, None


def user_owned_delivery_entity_names(user) -> set[str]:
    """Character and corporation names the user can contract deliveries to."""
    characters = list(user_characters(user))
    names = {
        (character.character_name or "").strip()
        for character in characters
        if (character.character_name or "").strip()
    }
    corp_ids = {
        character.corporation_id
        for character in characters
        if character.corporation_id is not None
    }
    if corp_ids:
        names.update(
            EveCorporation.objects.filter(corporation_id__in=corp_ids)
            .exclude(name="")
            .values_list("name", flat=True)
        )
    return names


def validate_owned_delivery_entity(user, contract_to: str) -> str | None:
    """
    Require contract_to to match an owned character or corporation name.

    Returns an error detail string, or None when valid.
    """
    name = (contract_to or "").strip()
    if not name:
        return "Delivery entity (contract_to) is required."
    owned = user_owned_delivery_entity_names(user)
    if name not in owned:
        return (
            "Delivery entity must be a character or corporation you own "
            f"(unknown: {name})."
        )
    return None
