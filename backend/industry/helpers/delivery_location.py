"""Facts about an order's delivery location for the order pages."""

from industry.helpers.facility_api import facility_key_for_system
from structures import dock_access
from structures.locations import visible_locations
from structures.stagings import hidden_deployment_ids


def shown_location_ids(user, location_ids) -> set[int]:
    """Which of these locations the viewer may see named. Orders are public;
    where they deliver follows the location's audience on the structure
    browser, and a deployment only shows to those who may know of it."""
    ids = {pk for pk in location_ids if pk is not None}
    if not ids:
        return ids
    return set(
        visible_locations(user, include_deleted=True)
        .filter(pk__in=ids)
        .exclude(location_id__in=hidden_deployment_ids(user))
        .values_list("pk", flat=True)
    )


def shown_location(user, location):
    """The location if the viewer may see it, else None."""
    if location is None or not shown_location_ids(user, [location.pk]):
        return None
    return location


def location_costed(location) -> bool:
    """Profit is planned with a facility profile. The staging always counts
    (orders there are costed today); elsewhere the system needs one."""
    if location.staging_active:
        return True
    return facility_key_for_system(location.solar_system_id) is not None


def order_location_fields(location) -> dict:
    return {
        "location_id": location.location_id,
        "location_name": location.location_name,
        "short_name": location.short_name or location.location_name,
        "solar_system_name": location.solar_system_name,
        "staging": location.staging_active,
        "deployment": location.deployment_active,
        "costed": location_costed(location),
        "dock_tickers": dock_access.dock_tickers(location),
    }
