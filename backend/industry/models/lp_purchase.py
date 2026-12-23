from django.conf import settings
from django.db import models
from django.utils import timezone


class IndustryLoyaltyPointPurchase(models.Model):
    """
    A builder's order to buy LP, or blueprints bought with it, from us.

    The buyer sends the ISK first, in a contract, then the LP team sends the
    LP or the blueprints. The price and the fee are the ones the buyer agreed
    to: a later change in the LP desk settings never touches an order. See
    docs/industry/lp-sales.md.
    """

    class Delivery(models.TextChoices):
        LP = "lp", "LP"
        BLUEPRINTS = "blueprints", "Blueprints"

    class Status(models.TextChoices):
        # In the buyer's help ticket; the team hasn't answered.
        ANSWERING = "answering", "Waiting for our answer"
        AWAITING_ISK = "awaiting_isk", "Waiting for the ISK"
        ISK_RECEIVED = "isk_received", "ISK received"
        COMPLETED = "completed", "Completed"
        CANT_FILL = "cant_fill", "We can't fill it"
        REFUNDED = "refunded", "ISK sent back"
        WITHDRAWN = "withdrawn", "Withdrawn"

    OPEN_STATUSES = (
        Status.ANSWERING,
        Status.AWAITING_ISK,
        Status.ISK_RECEIVED,
    )

    loyalty_point = models.ForeignKey(
        "industry.IndustryLoyaltyPoint",
        on_delete=models.PROTECT,
        related_name="purchases",
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="loyalty_point_purchases",
    )
    buyer_character_id = models.BigIntegerField()
    buyer_character_name = models.CharField(max_length=255)
    buyer_corporation_name = models.CharField(
        max_length=255, blank=True, default=""
    )
    delivery = models.CharField(max_length=16, choices=Delivery.choices)
    status = models.CharField(
        max_length=16, choices=Status.choices, db_index=True
    )
    quantity = models.BigIntegerField(help_text="LP the order uses.")
    isk_per_lp = models.PositiveIntegerField(
        help_text="Price the buyer agreed to."
    )
    conversion_fee_percent = models.PositiveSmallIntegerField(
        default=0,
        help_text="Fee the buyer agreed to; 0 when they get the LP itself.",
    )
    store_isk = models.BigIntegerField(
        default=0,
        help_text="ISK the LP store charges for the blueprints.",
    )
    total_isk = models.BigIntegerField(help_text="What the buyer pays.")
    send_to_id = models.BigIntegerField(
        help_text="Corporation the LP goes to, or character for blueprints."
    )
    send_to_name = models.CharField(max_length=255)
    contract_to = models.CharField(
        max_length=128,
        blank=True,
        default="",
        help_text="Corporation the buyer's ISK contract is for.",
    )
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="loyalty_point_purchases_handled",
    )
    ticket = models.OneToOneField(
        "help_tickets.HelpTicket",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="loyalty_point_purchase",
    )
    ticket_message_id = models.BigIntegerField(null=True, blank=True)
    uses_ticket = models.BooleanField(
        default=False,
        help_text="The order is talked through in a help ticket.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    status_changed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Industry loyalty point purchase"
        verbose_name_plural = "Industry loyalty point purchases"
        indexes = [
            models.Index(
                fields=["buyer", "-created_at"],
                name="industry_lp_purchase_buyer",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.reference}: {self.quantity:,} LP ({self.status})"

    @property
    def reference(self) -> str:
        """What the buyer writes in the contract's description."""
        return f"LP {self.pk}"

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES

    @property
    def lp_isk(self) -> int:
        return self.quantity * self.isk_per_lp

    @property
    def fee_isk(self) -> int:
        return self.total_isk - self.lp_isk - self.store_isk


class IndustryLoyaltyPointPurchaseItem(models.Model):
    """One ship the buyer is building, with what its blueprint cost then."""

    purchase = models.ForeignKey(
        IndustryLoyaltyPointPurchase,
        on_delete=models.CASCADE,
        related_name="items",
    )
    type_id = models.BigIntegerField(help_text="The ship.")
    type_name = models.CharField(max_length=255)
    quantity = models.PositiveIntegerField()
    lp_cost = models.PositiveIntegerField(help_text="LP for one blueprint.")
    isk_cost = models.BigIntegerField(
        help_text="LP store ISK for one blueprint."
    )

    class Meta:
        ordering = ["-lp_cost", "type_name"]
        verbose_name = "Industry loyalty point purchase item"
        verbose_name_plural = "Industry loyalty point purchase items"

    def __str__(self) -> str:
        return f"{self.quantity} × {self.type_name}"
