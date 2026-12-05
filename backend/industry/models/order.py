from datetime import datetime as dt_datetime, time as dt_time

from django.db import models
from django.utils import timezone

from eveonline.models import EveCharacterIndustryJob


class IndustryOrder(models.Model):
    """An industry order: a list of Eve types and quantities to build."""

    created_at = models.DateTimeField(auto_now_add=True)
    needed_by = models.DateField()
    fulfilled_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When this order was marked as fulfilled.",
    )
    public_short_code = models.CharField(
        max_length=3,
        db_index=True,
        help_text="3-character public code (Discord); unique among active (unfulfilled) orders.",
    )
    contract_to = models.CharField(
        max_length=255,
        blank=True,
        help_text="Contract recipient name (character or corporation), free text.",
    )
    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="industry_orders",
    )
    location = models.ForeignKey(
        "eveonline.EveLocation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="industry_orders",
        help_text="Station or structure where the order should be built/delivered.",
    )
    campaign = models.ForeignKey(
        "campaigns.Campaign",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="industry_orders",
        help_text="Optional live campaign this supply order supports.",
    )
    # Provisional orders were removed. starts_at, started_at,
    # selection_notified_at and IndustryOrderUnfulfilledItem stay until the
    # next release drops them, so old containers still running during a
    # deploy can read the table (docs/architecture/deploys.md).
    starts_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text=(
            "When a provisional order stops taking claims and selected "
            "builders are told to start. Empty means the order is open "
            "immediately."
        ),
    )
    started_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the provisional claiming period was closed.",
    )
    selection_notified_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When selected builders were told to start immediately.",
    )
    tribe_groups = models.ManyToManyField(
        "tribes.TribeGroup",
        blank=True,
        related_name="industry_orders",
        help_text="Tribe groups this order belongs to (reporting, town hall).",
    )
    profit_breakdown = models.JSONField(
        null=True,
        blank=True,
        help_text=(
            "Frozen profit/price breakdown for graphs and order summaries "
            "(rows, totals, assumptions, facility_key, compressed)."
        ),
    )
    profit_breakdown_computed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When profit_breakdown was last computed and stored.",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["starts_at"],
                name="industry_order_starts_at_idx",
            ),
        ]

    def __str__(self):
        return f"Order #{self.pk} ({self.character.character_name}, needed by {self.needed_by})"

    def order_period_end(self):
        """End of the order's relevant time period (needed_by EOD or fulfilled_at)."""
        if self.fulfilled_at is not None:
            return self.fulfilled_at
        end_of_day = timezone.make_aware(
            dt_datetime.combine(self.needed_by, dt_time.max)
        )
        return end_of_day

    def relevant_industry_jobs(self):
        """
        Industry jobs for this order's characters (owner + assignees) that
        overlap the order period: created_at through needed_by (or fulfilled_at).
        Includes in-progress and completed jobs in that window.
        """
        character_ids = {self.character_id}
        for item in self.items.prefetch_related("assignments").all():
            for assignment in item.assignments.all():
                character_ids.add(assignment.character_id)
        if not character_ids:
            return EveCharacterIndustryJob.objects.none()
        period_start = self.created_at
        period_end = self.order_period_end()
        return (
            EveCharacterIndustryJob.objects.filter(
                character_id__in=character_ids,
                end_date__gte=period_start,
                start_date__lte=period_end,
            )
            .select_related("character")
            .order_by("-end_date")
        )


class IndustryOrderItem(models.Model):
    """One line in an order: a quantity of a single Eve type."""

    order = models.ForeignKey(
        IndustryOrder,
        on_delete=models.CASCADE,
        related_name="items",
    )
    eve_type = models.ForeignKey(
        "eveuniverse.EveType",
        on_delete=models.PROTECT,
        related_name="+",
    )
    quantity = models.PositiveIntegerField()
    self_assign_maximum = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text=(
            "Per-character assignment cap for the first 48 hours after the order was "
            "created; after that window, only total line quantity limits assignments."
        ),
    )
    target_unit_price = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Target unit price (ISK) for this line; shown on the public order list.",
    )

    class Meta:
        ordering = ["id"]
        unique_together = [["order", "eve_type"]]

    def __str__(self):
        return f"{self.order}: {self.eve_type.name} x{self.quantity}"


class IndustryOrderItemAssignment(models.Model):
    """Assignment of part of an order item to a character to build."""

    order_item = models.ForeignKey(
        IndustryOrderItem,
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="industry_order_assignments",
    )
    quantity = models.PositiveIntegerField(
        help_text="Quantity of this item assigned to this character to build.",
    )
    target_unit_price = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Target unit price (ISK); set in admin.",
    )
    delivered_quantity = models.PositiveIntegerField(
        default=0,
        help_text="Units already delivered against this claim (supports partial deliveries).",
    )
    delivered_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When this assignment was fully delivered.",
    )
    has_blueprints = models.BooleanField(
        default=False,
        help_text="Whether the assignee has blueprints for this line.",
    )

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.order_item} → {self.character.character_name} x{self.quantity}"


class IndustryOrderUnfulfilledItem(models.Model):
    """Unused since provisional orders were removed; dropped in the next release."""

    order = models.ForeignKey(
        IndustryOrder,
        on_delete=models.CASCADE,
        related_name="unfulfilled_items",
    )
    eve_type = models.ForeignKey(
        "eveuniverse.EveType",
        on_delete=models.PROTECT,
        related_name="+",
    )
    quantity = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    imported_into = models.ForeignKey(
        IndustryOrder,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="imported_unfulfilled_items",
        help_text="Later order this remainder was imported into.",
    )

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return (
            f"{self.order}: unfulfilled {self.eve_type.name} x{self.quantity}"
        )


class IndustryOrderBlueprintCoordinator(models.Model):
    """
    Volunteer who can supply blueprints for selected ships on an order.

    Selection only — no quantity, runs, or delivery commitment.
    Multiple coordinators per order; one row per character.
    """

    order = models.ForeignKey(
        IndustryOrder,
        on_delete=models.CASCADE,
        related_name="blueprint_coordinators",
    )
    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="industry_order_blueprint_coordinators",
    )
    eve_types = models.ManyToManyField(
        "eveuniverse.EveType",
        related_name="+",
        blank=True,
        help_text="Order item types whose blueprints this character can supply.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "character"],
                name="uniq_order_blueprint_coordinator_character",
            ),
        ]

    def __str__(self):
        return (
            f"Order #{self.order_id} blueprint coordinator "
            f"{self.character.character_name}"
        )


class IndustryOrderMineralCoordinator(models.Model):
    """
    Volunteer who can supply selected minerals for an order.

    Selection only — no quantity or delivery commitment.
    Multiple coordinators per order; one row per character.
    """

    order = models.ForeignKey(
        IndustryOrder,
        on_delete=models.CASCADE,
        related_name="mineral_coordinators",
    )
    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="industry_order_mineral_coordinators",
    )
    eve_types = models.ManyToManyField(
        "eveuniverse.EveType",
        related_name="+",
        blank=True,
        help_text="Minerals from this order's BOM this character can supply.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "character"],
                name="uniq_order_mineral_coordinator_character",
            ),
        ]

    def __str__(self):
        return (
            f"Order #{self.order_id} mineral coordinator "
            f"{self.character.character_name}"
        )


class IndustryOrderPiCoordinator(models.Model):
    """
    Volunteer who can supply selected planetary materials for an order.

    Selection only — no quantity or delivery commitment.
    Multiple coordinators per order; one row per character.
    """

    order = models.ForeignKey(
        IndustryOrder,
        on_delete=models.CASCADE,
        related_name="pi_coordinators",
    )
    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="industry_order_pi_coordinators",
    )
    eve_types = models.ManyToManyField(
        "eveuniverse.EveType",
        related_name="+",
        blank=True,
        help_text="PI materials from this order's BOM this character can supply.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "character"],
                name="uniq_order_pi_coordinator_character",
            ),
        ]

    def __str__(self):
        return (
            f"Order #{self.order_id} PI coordinator "
            f"{self.character.character_name}"
        )
