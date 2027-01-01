from django.contrib.auth.models import User
from django.db import models
from eveuniverse.models import EveType

from fleets.models import EveFleet
from combatlog.models import CombatLog
from srp.fleet_roles import SrpFleetRole


class EveFleetShipReimbursement(models.Model):
    """
    Represents a SRP request
    """

    status_choices = (
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("withdrawn", "Withdrawn"),
    )
    category_choices = (
        ("logistics", "Logistics"),
        ("support", "Support"),
        ("dps", "DPS"),
        ("capital", "Capital"),
        ("other", "Other"),
    )
    # PROTECT: an SRP claim is a financial record. A fleet with claims is
    # cancelled, never deleted (fleets.helpers.removal).
    fleet = models.ForeignKey(
        EveFleet,
        on_delete=models.PROTECT,
        related_name="reimbursements",
        null=True,
    )
    external_killmail_link = models.CharField(max_length=255)
    status = models.CharField(
        max_length=32, choices=status_choices, default="pending"
    )
    category = models.CharField(
        max_length=32, choices=category_choices, null=True
    )

    # populated fields
    killmail_id = models.BigIntegerField(db_index=True)
    character_id = models.BigIntegerField()
    character_name = models.CharField(max_length=255)
    primary_character_id = models.BigIntegerField()
    primary_character_name = models.CharField(max_length=255)
    amount = models.BigIntegerField()
    reimbursement_program_amount = models.ForeignKey(
        "ShipReimbursementProgramAmount",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    ship_name = models.CharField(max_length=255)
    ship_type_id = models.BigIntegerField()
    is_corp_ship = models.BooleanField(default=False)
    corp_id = models.BigIntegerField(null=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)

    comments = models.CharField(max_length=255, null=True)
    # The victim was not tracked in the fleet, but another character on the
    # same account was. Reviewers see a warning.
    not_tracked_in_fleet = models.BooleanField(default=False)
    combat_log = models.ForeignKey(
        CombatLog, on_delete=models.SET_NULL, null=True
    )

    # What the reviewer checks, kept from when the claim was submitted: the feed
    # drops killmails after 30 days and fleets' fits change. Null on claims
    # from before December 2026.
    killmail_time = models.DateTimeField(null=True, blank=True)
    # db_default: containers of the release before insert without it.
    solar_system_name = models.CharField(
        max_length=100, blank=True, default="", db_default=""
    )
    # srp.fit_check.check_fit; null when the fleet had no fits to compare.
    fit_check = models.JSONField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    # Null on claims approved before January 2027: nobody wrote it down.
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # Who sent the ISK in game, and when. People pay before or after the
    # approval, so this is beside the status, not one of them.
    paid_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    paid_at = models.DateTimeField(null=True, blank=True)

    # Who rejected it, when and why (FLT-64). An FC of the fleet or an SRP
    # processor rejects; only a processor reverses it back to pending.
    denied_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    denied_at = models.DateTimeField(null=True, blank=True)
    denial_reason = models.CharField(max_length=500, blank=True, default="")
    denial_reversed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    denial_reversed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["status", "fleet", "user"]),
        ]


class ReimbursementAmountChange(models.Model):
    """A claim's amount was recalculated: what it was, and who changed it."""

    reimbursement = models.ForeignKey(
        EveFleetShipReimbursement,
        on_delete=models.CASCADE,
        related_name="amount_changes",
    )
    old_amount = models.BigIntegerField()
    new_amount = models.BigIntegerField()
    changed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.old_amount:,} to {self.new_amount:,} ISK"


class ShipReimbursementProgram(models.Model):
    """
    A reimbursement program for one EVE type.
    """

    eve_type = models.ForeignKey(
        EveType,
        on_delete=models.CASCADE,
        related_name="srp_reimbursement_programs",
    )
    # Its card on the SRP page; empty follows the ship's class
    # (srp.fleet_roles.program_role).
    # db_default: containers of the release before insert without it.
    fleet_role = models.CharField(
        max_length=32,
        choices=SrpFleetRole.choices,
        blank=True,
        default="",
        db_default="",
    )
    # What a fitted one is worth when we lose it (srp.coverage). The date is
    # kept when no value was found, so it isn't asked for every hour.
    typical_value = models.BigIntegerField(
        null=True, blank=True, editable=False
    )
    typical_value_at = models.DateTimeField(
        null=True, blank=True, editable=False
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)


class PodReimbursementProgram(models.Model):
    """Reimbursement program for one EveFittingPod."""

    fitting_pod = models.ForeignKey(
        "fittings.EveFittingPod",
        on_delete=models.CASCADE,
        related_name="pod_reimbursement_programs",
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)

    def __str__(self):
        return f"Pod SRP — {self.fitting_pod.name}"


class PodReimbursementProgramAmount(models.Model):
    """Time series of reimbursement amounts for one pod program."""

    program = models.ForeignKey(
        PodReimbursementProgram,
        on_delete=models.CASCADE,
        related_name="amounts",
    )
    srp_value = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)


class ShipReimbursementProgramAmount(models.Model):
    """
    Time series of reimbursement amounts for one program.
    """

    program = models.ForeignKey(
        ShipReimbursementProgram,
        on_delete=models.CASCADE,
        related_name="amounts",
    )
    srp_value = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
