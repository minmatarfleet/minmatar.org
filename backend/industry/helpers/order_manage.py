"""Order manager tools: access, audit rows and the location/catalog edits."""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q

from groups.helpers.feature_access import can_use_feature
from industry.models import IndustryManageAudit, IndustryProduct
from manage_hub.changes import saving

ORDER_MANAGE_FEATURE = "industry.order.manage"
SHORT_NAME_MAX = 32


def is_order_manager(user) -> bool:
    return bool(
        user.is_superuser or can_use_feature(user, ORDER_MANAGE_FEATURE)
    )


def record(user, action, target_id, changes, reason=""):
    return IndustryManageAudit.objects.create(
        user=user,
        action=action,
        target_id=str(target_id),
        changes=changes,
        reason=reason,
    )


def locations_visible_to(user):
    """EveLocations this manager may see: the structure browser's audience
    rules (#3679), so group-only and alliance-only structures stay hidden
    from managers outside their audience."""
    # pylint: disable=import-outside-toplevel
    from structures import locations as structure_locations

    return structure_locations.visible_locations(user)


def manageable_locations(user):
    """Locations orders deliver to, active or not, with their order counts,
    among those ``user`` may see.

    Includes inactive ones an order still points at, so they stay visible.
    """
    return (
        locations_visible_to(user)
        # distinct: the audience filter joins one row per matching audience
        # group, which would otherwise multiply the count.
        .annotate(order_count=Count("industry_orders", distinct=True))
        .filter(
            Q(industry_delivery=True)
            | Q(staging_active=True)
            | Q(order_count__gt=0)
        )
        .order_by("-staging_active", "-industry_delivery", "short_name")
    )


def location_row(location) -> dict:
    return {
        "location_id": location.location_id,
        "location_name": location.location_name,
        "short_name": location.short_name or location.location_name,
        "solar_system_name": location.solar_system_name,
        "staging": location.staging_active,
        "active": bool(location.industry_delivery or location.staging_active),
        "order_count": (
            getattr(location, "order_count", None)
            if hasattr(location, "order_count")
            else location.industry_orders.count()
        ),
    }


def clean_short_name(value: str) -> str | None:
    value = " ".join((value or "").split())
    if not value or len(value) > SHORT_NAME_MAX:
        return None
    return value


@transaction.atomic
def apply_location_change(user, location, *, short_name=None, active=None):
    """Edit or (de)activate a delivery location. Returns an error or None.

    A location is never deleted: deactivating only turns delivery off, so
    orders that already point at it keep it.
    """
    changes = {}
    if short_name is not None and short_name != location.short_name:
        changes["short_name"] = [location.short_name, short_name]
        location.short_name = short_name
    action = IndustryManageAudit.Action.LOCATION_EDITED
    if active is False and location.staging_active:
        return "The staging can't be turned off here."
    if active is not None and active != location.industry_delivery:
        changes["industry_delivery"] = [location.industry_delivery, active]
        location.industry_delivery = active
        if not active:
            action = IndustryManageAudit.Action.LOCATION_DEACTIVATED
    if not changes:
        return None
    with saving(user, location, kind="delivery"):
        location.save(update_fields=list(changes))
        record(user, action, location.location_id, changes)
    return None


def set_product_strategy(user, product: IndustryProduct, strategy: str):
    """Change a catalog entry's strategy. Returns an error or None."""
    if strategy == product.strategy:
        return None
    previous = product.strategy
    product.strategy = strategy
    try:
        product.clean()
    except ValidationError as exc:
        return "; ".join(exc.messages)
    with saving(user, product):
        product.save()
        record(
            user,
            IndustryManageAudit.Action.PRODUCT_STRATEGY,
            product.eve_type_id,
            {"strategy": [previous, strategy]},
        )
    return None
