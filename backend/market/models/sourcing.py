"""Parts for fitting orders that pilots buy ahead of time (#3889,
docs/market-sourcing.md).

Whoever runs fitting orders posts items. A pilot claims an amount, buys it in
Jita with their own ISK and contracts it to the poster, who pays by accepting
the contract in EVE. The site never holds ISK.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone
from eveuniverse.models import EveType

from eveonline.models import EveCharacter


class SourcingSettings(models.Model):
    """The one row of settings, edited in the Django admin. Read :meth:`load`.

    A change counts for new postings and claims: a claim keeps its price and
    its dates.
    """

    promised_limit = models.BigIntegerField(
        default=5_000_000_000,
        help_text="The most ISK all open postings together can end up paying.",
    )
    pilot_limit = models.BigIntegerField(
        default=1_000_000_000,
        help_text="The most ISK of unpaid claims one pilot can hold.",
    )
    start_days = models.PositiveSmallIntegerField(
        default=3,
        help_text="Days a pilot has to put a buy order up, or buy, before "
        "their claim ends.",
    )
    deliver_days = models.PositiveSmallIntegerField(
        default=14, help_text="Days from posting until items must arrive."
    )
    lookback_orders = models.PositiveSmallIntegerField(
        default=12, help_text="How many past fitting orders to look at."
    )
    used_orders = models.PositiveSmallIntegerField(
        default=2, help_text="Recommend only items used in this many of them."
    )
    trouble_orders = models.PositiveSmallIntegerField(
        default=2,
        help_text="Recommend an item that spiked, or was substituted, in "
        "this many of them.",
    )
    spike_pct = models.PositiveSmallIntegerField(
        default=20, help_text="A spike is this many % over the usual price..."
    )
    spike_isk = models.BigIntegerField(
        default=10_000_000,
        help_text="...and this much ISK over it for the whole order.",
    )
    minimum_spread_pct = models.PositiveSmallIntegerField(
        default=6,
        help_text="Leave out an item with less than this between Jita buy "
        "and sell: no pilot can make ISK on it.",
    )

    class Meta:
        verbose_name = "sourcing settings"
        verbose_name_plural = "sourcing settings"

    def __str__(self):
        return "Sourcing settings"

    @classmethod
    def load(cls) -> "SourcingSettings":
        """The saved row, or the defaults while nobody has changed them."""
        return cls.objects.order_by("pk").first() or cls()


class SourcingPosting(models.Model):
    """Items posted together, wanted by one date and paid by one pilot."""

    poster = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sourcing_postings",
    )
    character = models.ForeignKey(
        EveCharacter,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
        help_text="Contracts are made out to this character, who pays them.",
    )
    created_at = models.DateTimeField(default=timezone.now)
    due_at = models.DateTimeField(db_index=True)
    closed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Set it to stop new claims. Claims already made stand.",
    )

    class Meta:
        verbose_name = "sourcing posting"
        verbose_name_plural = "sourcing postings"
        ordering = ["-id"]

    def __str__(self):
        return f"Sourcing posting #{self.pk}"


class SourcingItem(models.Model):
    posting = models.ForeignKey(
        SourcingPosting, on_delete=models.CASCADE, related_name="items"
    )
    eve_type = models.ForeignKey(
        EveType, on_delete=models.PROTECT, related_name="+"
    )
    quantity = models.PositiveIntegerField()
    max_price = models.BigIntegerField(
        help_text="What one cost us when posted. A claim never pays more."
    )

    class Meta:
        verbose_name = "sourcing item"
        verbose_name_plural = "sourcing items"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["posting", "eve_type"], name="market_sourcing_item"
            ),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.eve_type_id}"


class SourcingClaim(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Being sourced"
        DONE = "done", "Paid"
        GIVEN_BACK = "given_back", "Given back"
        NOT_STARTED = "not_started", "No buy order in time"
        LATE = "late", "Not delivered in time"
        STOPPED = "stopped", "The poster or the pilot left"

    class Problem(models.TextChoices):
        """Why the pilot's contract doesn't count."""

        NONE = "", "None"
        MIXED = "mixed", "Holds other items too"
        PRICE = "price", "Asks more than the price"
        WANTS = "wants", "Asks for items"
        PLACE = "place", "Not in Jita"
        AMOUNT = "amount", "Holds more than claimed"

    item = models.ForeignKey(
        SourcingItem, on_delete=models.CASCADE, related_name="claims"
    )
    pilot = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sourcing_claims",
    )
    character = models.ForeignKey(
        EveCharacter,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
        help_text="The pilot's main. Any of their characters can buy and "
        "contract.",
    )
    quantity = models.PositiveIntegerField()
    unit_price = models.BigIntegerField()
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.ACTIVE
    )
    claimed_at = models.DateTimeField(default=timezone.now)
    start_by = models.DateTimeField()
    due_at = models.DateTimeField()
    started_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the site saw a buy order, a purchase or a contract.",
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    problem = models.CharField(
        max_length=16, choices=Problem.choices, blank=True, default=""
    )
    start_reminded_at = models.DateTimeField(null=True, blank=True)
    due_reminded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "sourcing claim"
        verbose_name_plural = "sourcing claims"
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["status"], name="market_sourcing_status"),
        ]

    def __str__(self):
        return f"Sourcing claim #{self.pk} ({self.status})"


class SourcingDelivery(models.Model):
    """A contract that counts toward a claim. Deleted if it falls through."""

    claim = models.ForeignKey(
        SourcingClaim, on_delete=models.CASCADE, related_name="deliveries"
    )
    contract_id = models.BigIntegerField()
    quantity = models.PositiveIntegerField()
    received_at = models.DateTimeField(default=timezone.now)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "sourcing delivery"
        verbose_name_plural = "sourcing deliveries"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["contract_id", "claim"],
                name="market_sourcing_delivery",
            ),
        ]

    def __str__(self):
        return f"Contract {self.contract_id} for claim {self.claim_id}"
