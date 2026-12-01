"""The Fleet Roles guides a fitting can be the standard fit of.

The values are the guide slugs in frontend/app/src/data/fleet-roles
(FleetRoleSlug). A fitting with a fleet role is the fit that guide's ship
card opens (View fitting, View skill plan) for the fitting's hull.
"""

from django.db import models


class FleetRole(models.TextChoices):
    DAMAGE = "damage", "Damage"
    REMOTE_REPAIR = "remote-repair", "Remote Repair"
    FLEET_SUPPORT = "fleet-support", "Fleet Support"
    CAPACITOR_WARFARE = "capacitor-warfare", "Capacitor Warfare"
    ELECTRONIC_WARFARE = "electronic-warfare", "Electronic Warfare"
    FLEET_DISRUPTION = "fleet-disruption", "Fleet Disruption"
