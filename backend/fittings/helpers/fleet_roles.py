"""What each fit does in its doctrine, in the Fleet Roles guides' words.

A doctrine reviewer can set the role (``EveDoctrineFitting.fleet_role``).
Without one it is worked out from the fitted modules, so a new fit lands
under the right heading by itself. Capitals and Alts are groups of their own:
their fits have no role. docs/fittings.md, "Roles on a doctrine", has the
rules.
"""

import re

from fittings.eft import fitted_modules
from fittings.fleet_role import FleetRole
from fittings.models import EveDoctrineFitting

# Doctrine lists that are a group on the page instead of a role.
GROUPS_WITHOUT_ROLE = ("alts", "capitals")

DAMAGE_PLACEMENTS = ("primary", "secondary")

# (role, a fitted module's name, how many of them make the fit that role).
# The first match wins: a command destroyer with three bursts is there for the
# bursts, not for its field generator.
MODULE_RULES = tuple(
    (role, re.compile(pattern, re.IGNORECASE), count)
    for role, pattern, count in (
        (FleetRole.FLEET_SUPPORT, r"Command Burst", 2),
        (
            FleetRole.FLEET_DISRUPTION,
            r"Interdiction Sphere Launcher|Micro Jump Field Generator",
            1,
        ),
        (FleetRole.FLEET_SUPPORT, r"Warp Disruption Field Generator", 1),
        (FleetRole.ELECTRONIC_WARFARE, r"\bECM\b(?! Burst)", 3),
        (
            FleetRole.REMOTE_REPAIR,
            r"Remote (Armor|Shield|Hull) (Repairer|Booster)"
            r"|Remote Capacitor Transmitter",
            2,
        ),
        # A Triglavian logistics ship fits a single repairer.
        (FleetRole.REMOTE_REPAIR, r"Mutadaptive Remote Armor Repairer", 1),
        (FleetRole.CAPACITOR_WARFARE, r"Energy Neutralizer", 3),
    )
)

SMARTBOMB = re.compile(r"Smartbomb", re.IGNORECASE)
SMARTBOMBS = 5


def role_from_fit(eft_format: str, placement: str) -> FleetRole | None:
    """The role a fit's modules give it in this list of the doctrine."""
    if placement in GROUPS_WITHOUT_ROLE:
        return None
    modules = fitted_modules(eft_format)

    def fitted(pattern) -> int:
        return sum(n for name, n in modules.items() if pattern.search(name))

    for role, pattern, count in MODULE_RULES:
        if fitted(pattern) >= count:
            return role
    if fitted(SMARTBOMB) >= SMARTBOMBS and placement != "primary":
        return FleetRole.FLEET_DISRUPTION
    if placement in DAMAGE_PLACEMENTS:
        return FleetRole.DAMAGE
    return FleetRole.FLEET_SUPPORT


def doctrine_role(placement: EveDoctrineFitting) -> FleetRole | None:
    """The role a fit has in a doctrine: the reviewers' choice, or its
    modules'."""
    if placement.fleet_role and placement.role not in GROUPS_WITHOUT_ROLE:
        return FleetRole(placement.fleet_role)
    return role_from_fit(placement.fitting.eft_format, placement.role)


def is_main_ship(role: FleetRole | None, placement: str) -> bool:
    """The doctrine's own ship: what everyone who can should bring."""
    return placement == "primary" and role == FleetRole.DAMAGE
