"""Personal-owned, globally visible fitting buy / Jita shopping orders."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone
from eveuniverse.models import EveType

from fittings.models import EveFitting


class FittingBuyOrderStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING_FITTING = "pending_fitting", "Pending fitting"
    COMPLETED = "completed", "Completed"
    ARCHIVED = "archived", "Archived"

    @classmethod
    def hidden_from_default_list(cls) -> tuple[str, ...]:
        return (cls.COMPLETED, cls.ARCHIVED)


class FittingBuyGuideStep(models.TextChoices):
    """Derived workflow steps (not stored — computed from order state)."""

    STOCK = "stock", "On-hand stock"
    PURCHASE = "purchase", "Purchase & landed"
    CONTRACT = "contract", "Contract prices"


class FittingBuyJitaCheckStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    RUNNING = "running", "Running"
    COMPLETE = "complete", "Complete"
    FAILED = "failed", "Failed"


class FittingBuyContractType(models.TextChoices):
    """Who the finished hulls are contracted to (drives contract fees)."""

    ALLIANCE = "alliance", "Alliance contract"
    PUBLIC = "public", "Public contract"


DEFAULT_CONTRACT_MARKUP_PCT = 20


class FittingBuyOrder(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="fitting_buy_orders",
    )
    status = models.CharField(
        max_length=16,
        choices=FittingBuyOrderStatus.choices,
        default=FittingBuyOrderStatus.DRAFT,
        db_index=True,
    )
    notes = models.TextField(blank=True, default="")
    stock_paste = models.TextField(
        null=True,
        blank=True,
        default=None,
        help_text=(
            "Raw inventory / Multibuy paste applied against the BOM. "
            "Null means the on-hand stock step is not done yet; empty string "
            "means the owner skipped or cleared stock."
        ),
    )
    include_hull = models.BooleanField(
        default=False,
        help_text="If false, hulls are excluded from the shopping list.",
    )
    jita_checked_at = models.DateTimeField(null=True, blank=True)
    shopping_allocations = models.JSONField(
        default=dict,
        blank=True,
        help_text=(
            "Buy splits for short types: "
            '{ "<preferred_type_id>": [{"type_id": int, "qty": int}, ...] }.'
        ),
    )
    variant_jita_cache = models.JSONField(
        default=dict,
        blank=True,
        help_text=(
            "Jita depth for short-item variants from the last check: "
            '{ "<type_id>": {"volume", "order_count", "sell_min"} }.'
        ),
    )
    contract_markup_pct = models.DecimalField(
        max_digits=5,
        decimal_places=1,
        default=DEFAULT_CONTRACT_MARKUP_PCT,
        help_text="Markup over landed cost used for recommended contract prices.",
    )
    contract_type = models.CharField(
        max_length=16,
        choices=FittingBuyContractType.choices,
        default=FittingBuyContractType.ALLIANCE,
        help_text="Contract availability; public contracts pay a broker fee.",
    )
    hull_industry_sources = models.JSONField(
        default=dict,
        blank=True,
        help_text=(
            "Hull price source when no open industry ask exists: "
            '{ "<ship_type_id>": <industry_order_id> } or 0 to use Jita.'
        ),
    )
    # Set for a purchase list made on an industry order's Fittings tab.
    industry_order = models.ForeignKey(
        "industry.IndustryOrder",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fitting_buy_orders",
        help_text="The industry order whose Fittings tab made this one.",
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        verbose_name = "fitting buy order"
        verbose_name_plural = "fitting buy orders"

    def __str__(self):
        return f"Order #{self.pk} ({self.owner_id})"


class FittingBuyOrderLine(models.Model):
    order = models.ForeignKey(
        FittingBuyOrder,
        on_delete=models.CASCADE,
        related_name="lines",
    )
    fitting = models.ForeignKey(
        EveFitting,
        on_delete=models.PROTECT,
        related_name="fitting_buy_order_lines",
        null=True,
        blank=True,
        help_text="Site fitting. Empty for a fit the owner pasted in.",
    )
    custom_eft = models.TextField(
        blank=True,
        default="",
        help_text=(
            "EFT the owner pasted in, used instead of a site fitting. "
            "Private to this order: no EveFitting is created."
        ),
    )
    custom_name = models.CharField(max_length=255, blank=True, default="")
    custom_ship_id = models.IntegerField(null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    swaps = models.JSONField(
        default=list,
        blank=True,
        help_text=(
            "List of {preferred_type_id, substitute_type_id, notes?} applied "
            "to this line."
        ),
    )
    swap_hull_qty = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text=(
            "When set with swaps, this many hulls use the swapped EFT; "
            "the rest keep the original fit. Null means all hulls are swapped."
        ),
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = "fitting buy order line"
        verbose_name_plural = "fitting buy order lines"
        constraints = [
            models.UniqueConstraint(
                fields=["order", "fitting"],
                name="unique_fitting_buy_order_fitting",
            ),
            models.CheckConstraint(
                condition=models.Q(fitting__isnull=False)
                | ~models.Q(custom_eft=""),
                name="fitting_buy_line_fitting_or_custom_eft",
            ),
        ]

    def __str__(self):
        return f"{self.fit_name} x{self.quantity} on order {self.order_id}"

    @property
    def is_custom(self) -> bool:
        return self.fitting_id is None

    @property
    def eft_format(self) -> str:
        """The fit's EFT: the site fitting's, or the pasted one."""
        if self.fitting_id is not None:
            return self.fitting.eft_format or ""
        return self.custom_eft or ""

    @property
    def fit_name(self) -> str:
        if self.fitting_id is not None:
            return self.fitting.name
        return self.custom_name

    @property
    def fit_ship_id(self) -> int:
        if self.fitting_id is not None:
            return int(self.fitting.ship_id or 0)
        return int(self.custom_ship_id or 0)


class FittingBuyOrderItem(models.Model):
    order = models.ForeignKey(
        FittingBuyOrder,
        on_delete=models.CASCADE,
        related_name="items",
    )
    eve_type = models.ForeignKey(
        EveType,
        on_delete=models.PROTECT,
        related_name="+",
    )
    needed_qty = models.PositiveIntegerField(default=0)
    stock_qty = models.PositiveIntegerField(default=0)
    buy_qty = models.PositiveIntegerField(default=0)
    jita_sell_volume = models.BigIntegerField(null=True, blank=True)
    jita_sell_min = models.DecimalField(
        max_digits=32,
        decimal_places=2,
        null=True,
        blank=True,
    )
    jita_order_count = models.PositiveIntegerField(null=True, blank=True)
    unit_price = models.DecimalField(
        max_digits=32,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Actual landed unit price pasted by the owner.",
    )

    class Meta:
        ordering = ["eve_type__name"]
        verbose_name = "fitting buy order item"
        verbose_name_plural = "fitting buy order items"
        constraints = [
            models.UniqueConstraint(
                fields=["order", "eve_type"],
                name="unique_fitting_buy_order_item_type",
            ),
        ]

    def __str__(self):
        return (
            f"{self.eve_type_id} buy {self.buy_qty} on order {self.order_id}"
        )

    @property
    def shortfall(self) -> int | None:
        if self.jita_sell_volume is None:
            return None
        return max(0, self.buy_qty - int(self.jita_sell_volume))


class FittingBuyJitaCheck(models.Model):
    order = models.ForeignKey(
        FittingBuyOrder,
        on_delete=models.CASCADE,
        related_name="jita_checks",
    )
    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="+",
    )
    status = models.CharField(
        max_length=16,
        choices=FittingBuyJitaCheckStatus.choices,
        default=FittingBuyJitaCheckStatus.PENDING,
        db_index=True,
    )
    force_refresh = models.BooleanField(default=False)
    type_ids = models.JSONField(default=list, blank=True)
    done_count = models.PositiveIntegerField(default=0)
    total_count = models.PositiveIntegerField(default=0)
    results = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "fitting buy Jita check"
        verbose_name_plural = "fitting buy Jita checks"

    def __str__(self):
        return f"Jita check {self.pk} order {self.order_id} ({self.status})"
