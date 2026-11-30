from django.core.exceptions import ValidationError
from django.db import models

from eveonline.models import EveCorporationContract, EveLocation

FREIGHT_CORPORATION_ID = 98705678
FREIGHT_CONTRACT_TYPE = "courier"
# The tribe group that hauls freight contracts; its settings switch the
# freight Discord posts on (tribes.TribeGroup.freight_*).
FREIGHT_TRIBE_GROUP_CODE = "supply.freighters"


def _visible_freight_records(
    records, user, *, origin_field, destination_field
):
    # pylint: disable=import-outside-toplevel
    from freight.helpers.permissions import can_view_shadow_contracts

    if can_view_shadow_contracts(user):
        return records
    # Keep matching retired routes so retirement preserves visibility.
    shadow_route = EveFreightRoute.objects.filter(
        origin_location_id=models.OuterRef(origin_field),
        destination_location_id=models.OuterRef(destination_field),
        shadow_contracts=True,
    )
    return records.filter(~models.Exists(shadow_route))


def visible_freight_contracts(contracts, user):
    """Apply directional visibility to a courier contract queryset."""
    return _visible_freight_records(
        contracts,
        user,
        origin_field="start_location_id",
        destination_field="end_location_id",
    )


class FreightContractQuerySet(models.QuerySet):
    def visible_to(self, user):
        return visible_freight_contracts(self, user)

    def active(self):
        return self.filter(status__in=["outstanding", "in_progress"])

    def finished(self):
        return self.filter(status="finished")


class FreightContractManager(
    models.Manager.from_queryset(FreightContractQuerySet)
):
    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(
                type=FREIGHT_CONTRACT_TYPE,
                assignee_id=FREIGHT_CORPORATION_ID,
            )
        )


class FreightContract(EveCorporationContract):
    """Courier contracts assigned to MFL, regardless of which corp last synced the ESI row."""

    objects = FreightContractManager()

    class Meta:
        proxy = True


class EveFreightRouteQuerySet(models.QuerySet):
    def available(self):
        """Routes a pilot can book.

        The route itself is on, and both ends are still freight locations.
        """
        return self.filter(
            active=True,
            origin_location__freight_active=True,
            destination_location__freight_active=True,
        )

    def visible_to(self, user):
        return _visible_freight_records(
            self,
            user,
            origin_field="origin_location_id",
            destination_field="destination_location_id",
        )


class EveFreightRoute(models.Model):
    """Model for a freight route. One direction only; set up the reverse as a separate route."""

    objects = EveFreightRouteQuerySet.as_manager()

    class RouteType(models.TextChoices):
        RATE = "rate", "Rate (ISK/m³ + collateral %)"
        FIXED = "fixed", "Fixed fee (max m³ + max collateral)"

    origin_location = models.ForeignKey(
        EveLocation,
        on_delete=models.CASCADE,
        related_name="origin_freight_routes",
        null=True,
    )
    destination_location = models.ForeignKey(
        EveLocation,
        on_delete=models.CASCADE,
        related_name="destination_freight_routes",
        null=True,
    )
    route_type = models.CharField(
        max_length=16,
        choices=RouteType.choices,
        default=RouteType.RATE,
        help_text=(
            "Rate: isk_per_m3 and collateral_modifier. "
            "Fixed: flat fee with max volume and max collateral."
        ),
    )
    isk_per_m3 = models.BigIntegerField(
        default=0,
        help_text="Flat ISK charged per m³ for this route (rate type only).",
    )
    collateral_modifier = models.FloatField(
        default=0,
        help_text=(
            "Optional: extra ISK per 1 ISK collateral "
            "(e.g. 0.01 = 1%% of collateral). Applies to both route types."
        ),
    )
    fixed_fee_millions = models.FloatField(
        default=0,
        help_text="Flat reward in millions of ISK (fixed type only).",
    )
    xl_fee_millions = models.FloatField(
        default=0,
        help_text=(
            "Extra flat reward in millions of ISK added when the contract "
            "volume exceeds 350,000 m³ (fixed type only)."
        ),
    )
    max_m3 = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Maximum contract volume in m³ (fixed type).",
    )
    max_collateral = models.BigIntegerField(
        null=True,
        blank=True,
        help_text="Maximum collateral in ISK (fixed type).",
    )
    expiration_days = models.PositiveSmallIntegerField(
        default=3,
        help_text="Contract expiration time in days (how long the contract is available to accept).",
    )
    days_to_complete = models.PositiveSmallIntegerField(
        default=3,
        help_text="Days allowed to complete the contract after acceptance.",
    )
    active = models.BooleanField(default=True)
    shadow_contracts = models.BooleanField(
        default=False,
        db_default=False,
        verbose_name="Shadow contracts",
        help_text="Hide this route and its contracts from public freight pages.",
    )

    def clean(self):
        super().clean()
        if not self.active:
            return
        closed = [
            str(location)
            for location in (
                self.origin_location,
                self.destination_location,
            )
            if location is not None and not location.freight_active
        ]
        if not closed:
            return
        if len(closed) == 1:
            message = (
                f"This route stays off while {closed[0]} "
                "is not a freight location."
            )
        else:
            message = (
                "This route stays off while "
                + " and ".join(closed)
                + " are not freight locations."
            )
        raise ValidationError({"active": message})

    def __str__(self):
        origin_name = (
            self.origin_location.short_name
            if self.origin_location
            else "Unknown"
        )
        dest_name = (
            self.destination_location.short_name
            if self.destination_location
            else "Unknown"
        )
        return f"{origin_name} -> {dest_name}"


class FreightContractAnnouncement(models.Model):
    """A courier contract already posted to the freight group's channel.

    Claimed before the post so two syncs can't both announce it.
    """

    contract_id = models.BigIntegerField(primary_key=True)
    announced_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Contract {self.contract_id} announced"
