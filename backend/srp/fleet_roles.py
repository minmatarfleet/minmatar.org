"""The fleet role a ship is reimbursed for: its card on the SRP page.

Fleet Roles guides' roles (``fittings.fleet_role``), plus cynos and the three
kinds of capital, which have no role on a doctrine.
"""

from django.db import models

from fittings.fleet_role import FleetRole


class SrpFleetRole(models.TextChoices):
    """In the order the cards are shown."""

    DAMAGE = FleetRole.DAMAGE.value, FleetRole.DAMAGE.label
    REMOTE_REPAIR = (
        FleetRole.REMOTE_REPAIR.value,
        FleetRole.REMOTE_REPAIR.label,
    )
    FLEET_SUPPORT = (
        FleetRole.FLEET_SUPPORT.value,
        FleetRole.FLEET_SUPPORT.label,
    )
    DREADNOUGHTS = "dreadnoughts", "Dreadnoughts"
    CARRIERS = "carriers", "Carriers"
    FORCE_AUXILIARIES = "force-auxiliaries", "Force Auxiliaries"
    FLEET_DISRUPTION = (
        FleetRole.FLEET_DISRUPTION.value,
        FleetRole.FLEET_DISRUPTION.label,
    )
    CYNOS = "cynos", "Cynos"
    CAPACITOR_WARFARE = (
        FleetRole.CAPACITOR_WARFARE.value,
        FleetRole.CAPACITOR_WARFARE.label,
    )


_ROLE_BY_GROUP = {
    "Logistics": SrpFleetRole.REMOTE_REPAIR,
    "Logistics Frigate": SrpFleetRole.REMOTE_REPAIR,
    "Dreadnought": SrpFleetRole.DREADNOUGHTS,
    "Lancer Dreadnought": SrpFleetRole.DREADNOUGHTS,
    "Carrier": SrpFleetRole.CARRIERS,
    "Supercarrier": SrpFleetRole.CARRIERS,
    "Force Auxiliary": SrpFleetRole.FORCE_AUXILIARIES,
    "Interdictor": SrpFleetRole.FLEET_DISRUPTION,
    "Command Destroyer": SrpFleetRole.FLEET_DISRUPTION,
    "Force Recon Ship": SrpFleetRole.CYNOS,
    "Battleship": SrpFleetRole.DAMAGE,
}


def role_from_class(group_name: str) -> SrpFleetRole:
    """The role a ship's class suggests, for one nobody has placed yet."""
    return _ROLE_BY_GROUP.get(group_name, SrpFleetRole.FLEET_SUPPORT)


def program_role(program) -> SrpFleetRole:
    """A program's card. Needs ``eve_type__eve_group`` loaded."""
    if program.fleet_role:
        return SrpFleetRole(program.fleet_role)
    return role_from_class(program.eve_type.eve_group.name)
