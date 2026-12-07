"""Tell the pilots who picked a ship that their fleet was cancelled (FLT-11).

When an FC cancels a fleet, every pilot who picked a ship for it on the site
gets one short Discord DM. It is a cancel notice only: nothing is sent before
a fleet (the alliance doesn't allow pre-pings).

The DM goes through the notifications app (``fleets.cancelled``), so a pilot
can turn it off on Account > Notifications, deliveries are paced under
Discord's DM budget, and the idempotency key sends each pilot at most one DM
per cancelled fleet however often this runs. It runs in a worker
(``fleets.tasks.notify_cancelled_fleet_pilots``), never in the web request.
"""

from django.contrib.auth.models import User

from app.links import fleet_url
from notifications.service import notify_users
from notifications.types.fleets import FLEET_CANCELLED


def _fc_name(fleet) -> str:
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.private_fleet_discord import _fc_name as fc_name

    return fc_name(fleet)


def ship_picker_users(fleet) -> list[User]:
    """Accounts with a character that picked a ship for this fleet, not the
    FC's own."""
    # pylint: disable=import-outside-toplevel
    from fleets.models import EveFleetShipVolunteer

    character_ids = EveFleetShipVolunteer.objects.filter(
        eve_fleet=fleet
    ).values_list("character_id", flat=True)
    users = User.objects.filter(
        evecharacter__character_id__in=character_ids, is_active=True
    ).distinct()
    if fleet.created_by_id:
        users = users.exclude(id=fleet.created_by_id)
    return list(users.order_by("id"))


def notify_ship_pickers(fleet) -> int:
    """Queue the cancel DM for each ship picker; returns how many were new."""
    if fleet.status != "cancelled":
        return 0
    users = ship_picker_users(fleet)
    if not users:
        return 0
    context = {
        "fleet_id": fleet.id,
        "title": fleet.objective or f"Fleet {fleet.id}",
        "fc_name": _fc_name(fleet),
        "start": fleet.start_time.strftime("%a %d %b, %H:%M EVE"),
        "url": fleet_url(fleet.id),
    }
    deliveries = notify_users(
        users,
        FLEET_CANCELLED.key,
        context,
        idempotency_key=f"{FLEET_CANCELLED.key}:{fleet.id}",
        stagger_rate_limited_channels=True,
    )
    return len(deliveries)
