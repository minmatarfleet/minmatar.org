"""Fitted doctrine ships ordered to a place (#3882, docs/ship-orders.md).

A buyer picks fits and a destination and sees one price. A supplier buys the
parts, ships them, fits the ships there and makes one contract, which the
buyer pays by accepting it in EVE. The site never holds ISK.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from eveonline.models import EveCharacter, EveLocation
from fittings.models import EveFitting


class ShipOrderSettings(models.Model):
    """The one row of settings, edited in the Django admin. Read :meth:`load`.

    A change counts for new orders: a placed order keeps its price.
    """

    markup_pct = models.DecimalField(
        max_digits=5,
        decimal_places=1,
        default=10,
        help_text="What a supplier earns, in % of the parts and the freight.",
    )
    accept_days = models.PositiveSmallIntegerField(
        default=7,
        help_text="Days a buyer has to accept the contract.",
    )
    open_days = models.PositiveSmallIntegerField(
        default=7,
        help_text="Days an order waits for a supplier before it ends.",
    )

    class Meta:
        verbose_name = "ship order settings"
        verbose_name_plural = "ship order settings"

    def __str__(self):
        return "Ship order settings"

    @classmethod
    def load(cls) -> "ShipOrderSettings":
        """The saved row, or the defaults while nobody has changed them."""
        return cls.objects.order_by("pk").first() or cls()


class ShipOrder(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Waiting for a supplier"
        BUYING = "buying", "Buying the parts"
        BOUGHT = "bought", "Parts bought"
        SENT = "sent", "On the way"
        READY = "ready", "Contract up"
        DONE = "done", "Accepted"
        CANCELLED = "cancelled", "Cancelled by the buyer"
        LAPSED = "lapsed", "Nobody took it"
        RELEASED = "released", "Not accepted in time"

    class Problem(models.TextChoices):
        """Why the supplier's contract isn't shown to the buyer."""

        NONE = "", "None"
        SHIPS = "ships", "Other ships than ordered"
        PRICE = "price", "Asks more than the price"
        WANTS = "wants", "Asks for items"
        PLACE = "place", "At another place"

    # The supplier is working on it, and the site looks for their contract.
    WORKING = (Status.BUYING, Status.BOUGHT, Status.SENT)
    WITH_SUPPLIER = (*WORKING, Status.READY)
    LIVE = (Status.OPEN, *WITH_SUPPLIER)

    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.OPEN
    )
    # Kept when the account goes: a supplier may have bought the ships.
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ship_orders",
    )
    character = models.ForeignKey(
        EveCharacter,
        on_delete=models.CASCADE,
        related_name="ship_orders",
        help_text="Who the contract is for.",
    )
    destination = models.ForeignKey(
        EveLocation, on_delete=models.PROTECT, related_name="ship_orders"
    )
    supplier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="supplied_ship_orders",
    )
    supplier_character = models.ForeignKey(
        EveCharacter,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="supplied_ship_orders",
    )
    fitting_order = models.ForeignKey(
        "market.FittingBuyOrder",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="The supplier's shopping list, made when they took it.",
    )

    # Fixed when the order is placed.
    parts_isk = models.BigIntegerField()
    freight_isk = models.BigIntegerField()
    price = models.BigIntegerField(help_text="What the buyer pays.")
    volume_m3 = models.FloatField()
    freight_contracts = models.PositiveSmallIntegerField(default=1)
    freight_days = models.PositiveSmallIntegerField(
        help_text="Days the route's hauler has to deliver."
    )

    ready_on = models.DateField(help_text="The day it should be ready.")
    created_at = models.DateTimeField(default=timezone.now)
    opened_at = models.DateTimeField(
        default=timezone.now,
        help_text="Since when it waits for a supplier.",
    )
    taken_at = models.DateTimeField(null=True, blank=True)
    bought_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    accept_by = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    contract_id = models.BigIntegerField(null=True, blank=True, unique=True)
    problem = models.CharField(
        max_length=16, choices=Problem.choices, blank=True, default=""
    )
    problem_detail = models.CharField(max_length=300, blank=True, default="")
    missing = models.CharField(
        max_length=300,
        blank=True,
        default="",
        help_text="Parts of the fits the contract doesn't hold.",
    )

    class Meta:
        verbose_name = "ship order"
        verbose_name_plural = "ship orders"
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["status"], name="market_shiporder_status"),
        ]

    def __str__(self):
        return f"Ship order #{self.pk} ({self.status})"

    @property
    def required_isk(self) -> int:
        """What the supplier lays out."""
        return self.parts_isk + self.freight_isk

    @property
    def supplier_isk(self) -> int:
        """What the supplier makes."""
        return self.price - self.required_isk


class ShipOrderLine(models.Model):
    """One fit on an order, as it was when the order was placed."""

    order = models.ForeignKey(
        ShipOrder, on_delete=models.CASCADE, related_name="lines"
    )
    fitting = models.ForeignKey(
        EveFitting, on_delete=models.PROTECT, related_name="+"
    )
    name = models.CharField(max_length=255)
    ship_id = models.IntegerField()
    quantity = models.PositiveIntegerField()
    unit_parts_isk = models.BigIntegerField()
    unit_price = models.BigIntegerField()
    parts = models.JSONField(
        help_text='One ship with its fit: {"<type_id>": quantity}.'
    )

    class Meta:
        verbose_name = "ship order line"
        verbose_name_plural = "ship order lines"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "fitting"], name="market_shiporder_fit"
            ),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.name}"
