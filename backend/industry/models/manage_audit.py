from django.conf import settings
from django.db import models


class IndustryManageAudit(models.Model):
    """Who changed what on the order manager tools, and why."""

    class Action(models.TextChoices):
        ORDER_CANCELLED = "order_cancelled", "Order cancelled"
        LOCATION_ADDED = "location_added", "Delivery location added"
        LOCATION_EDITED = "location_edited", "Delivery location edited"
        LOCATION_DEACTIVATED = (
            "location_deactivated",
            "Delivery location deactivated",
        )
        PRODUCT_STRATEGY = "product_strategy", "Catalog strategy changed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    action = models.CharField(max_length=32, choices=Action.choices)
    target_id = models.CharField(max_length=64)
    changes = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["action", "target_id"])]

    def __str__(self):
        return f"{self.action} {self.target_id} by {self.user_id}"
