"""More upcoming fleets, for the filters of the Fleet Schedule (#4075).

Three fleets at the Homebase in the days after the ones to scout for, which
are strategic and form up elsewhere: a training fleet, and two tribe fleets
open to the alliance, one of them of the group the FC is in.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from fleets.models import EveFleet

TRAINING, DREADS, COMMANDERS = 4075, 4076, 4077


def seed_fleet_schedule(admin: User, dreads_id: int, commanders_id: int):
    source = EveFleet.objects.get(id=124)
    for fleet_id, objective, days, fleet_type, host_group_id in (
        (TRAINING, "Learn to scout", 1, "training", None),
        (DREADS, "Dread practice", 2, "non_strategic", dreads_id),
        (COMMANDERS, "FC workshop", 3, "non_strategic", commanders_id),
    ):
        EveFleet.objects.create(
            id=fleet_id,
            type=fleet_type,
            objective=objective,
            start_time=timezone.now() + timedelta(days=days),
            created_by=admin,
            audience=source.audience if host_group_id is None else None,
            location=source.location,
            disable_motd=True,
            host_group_id=host_group_id,
            open_to_alliance=host_group_id is not None,
        )
