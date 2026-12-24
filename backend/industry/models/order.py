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
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="industry_orders_created",
        help_text="The user who submitted the order.",
    )
    idempotency_key = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        help_text=(
            "Key the order form sent with the create request. A second "
            "create with the same key from the same user returns this order."
        ),
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # NULL keys never collide, so orders from clients that send no
            # key (and every order made before the key) are unaffected.
            models.UniqueConstraint(
                fields=["created_by", "idempotency_key"],
                name="industry_order_unique_idempotency_key_per_user",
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
    # "Fitting included" (#3557): the line is still its hull, and the builder
    # also delivers each hull fitted with this EFT block. Blank otherwise.
    fit_eft = models.TextField(
        blank=True,
        default="",
        help_text="EFT block of the fitting the builder delivers with each hull.",
    )

    class Meta:
        ordering = ["id"]
        unique_together = [["order", "eve_type"]]

    @property
    def fitting_included(self) -> bool:
        return bool(self.fit_eft)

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


class IndustryOrderLpOffer(models.Model):
    """
    LP a pilot says they can put into an order's navy blueprints.

    A promise, not a sale: the pilot and the contractor agree the price and
    move the LP between themselves. One row per pilot and currency.
    """

    order = models.ForeignKey(
        IndustryOrder,
        on_delete=models.CASCADE,
        related_name="lp_offers",
    )
    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="industry_order_lp_offers",
    )
    corporation_id = models.BigIntegerField(
        help_text="Corporation whose loyalty points are offered."
    )
    quantity = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-quantity", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "character", "corporation_id"],
                name="uniq_order_lp_offer_character_corporation",
            ),
        ]

    def __str__(self):
        return (
            f"Order #{self.order_id} {self.quantity:,} LP from "
            f"{self.character.character_name}"
        )
