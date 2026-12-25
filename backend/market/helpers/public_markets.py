"""Which markets the endpoints open to everyone may answer for."""

from collections.abc import Iterable

from ninja.errors import HttpError

from eveonline.models import EveLocation
from structures.stagings import known_location_ids


def public_market_ids(location_ids: Iterable[int]) -> set[int]:
    """The ones a signed-out visitor may be told about. Their responses are
    cached for everyone, so nobody gets more. The home staging always counts:
    the seeding page names it."""
    ids = set(location_ids)
    home = EveLocation.objects.filter(
        location_id__in=ids, staging_active=True
    ).values_list("location_id", flat=True)
    return known_location_ids(None, ids) | set(home)


def require_public_market(location_id: int) -> None:
    """404 for a market not public, the same as for one that isn't there."""
    if not public_market_ids([location_id]):
        raise HttpError(404, "Location not found or not market-active")
