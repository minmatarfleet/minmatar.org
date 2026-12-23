"""Who is bringing what to a staging market, for everyone to see (#3886).

Not a ``FittingBuyOrder``: that is one pilot's shopping workflow for fits
(stock, Jita check, contract prices), kept until they finish it. A seeding
order is a short promise to a market, of items and fits, that lapses alone.
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.models import EveLocation
from fittings.models import EveFitting

SEEDING_ORDER_LIFETIME = timedelta(days=3)


class SeedingOrderStatus(models.TextChoices):
    OPEN = "open", "On the way"
    LISTED = "listed", "Listed"
    CANCELLED = "cancelled", "Cancelled"


class SeedingHaul(models.TextChoices):
    FREIGHT = "freight", "Alliance freight"
    SELF = "self", "Haul it yourself"


class MarketSeedingOrderQuerySet(models.QuerySet):
    def on_the_way(self):
        return self.filter(
            status=SeedingOrderStatus.OPEN, expires_at__gt=timezone.now()
        )


class MarketSeedingOrder(models.Model):
    objects = MarketSeedingOrderQuerySet.as_manager()

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="market_seeding_orders",
    )
    location = models.ForeignKey(
        EveLocation,
        on_delete=models.CASCADE,
        related_name="market_seeding_orders",
    )
    status = models.CharField(
        max_length=16,
        choices=SeedingOrderStatus.choices,
        default=SeedingOrderStatus.OPEN,
    )
    haul = models.CharField(
        max_length=16,
        choices=SeedingHaul.choices,
        default=SeedingHaul.FREIGHT,
    )
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(
        help_text="Saving the order again starts its 3 days over."
    )
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "market seeding order"
        verbose_name_plural = "market seeding orders"
        ordering = ["-id"]
        indexes = [
            models.Index(
                fields=["location", "status", "expires_at"],
                name="market_seeding_loc_open",
            ),
        ]

    def __str__(self):
        return f"Seeding order #{self.pk} ({self.owner_id})"


class MarketSeedingOrderLine(models.Model):
    """One item or one fit on an order: exactly one of the two is set."""

    order = models.ForeignKey(
        MarketSeedingOrder, on_delete=models.CASCADE, related_name="lines"
    )
    item = models.ForeignKey(
        EveType,
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
    )
    fitting = models.ForeignKey(
        EveFitting,
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
    )
    quantity = models.PositiveIntegerField()

    class Meta:
        verbose_name = "market seeding order line"
        verbose_name_plural = "market seeding order lines"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "item"], name="market_seeding_line_item"
            ),
            models.UniqueConstraint(
                fields=["order", "fitting"], name="market_seeding_line_fit"
            ),
        ]

    def __str__(self):
        return f"{self.item_id or self.fitting_id} x{self.quantity}"
