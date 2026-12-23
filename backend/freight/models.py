from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Subquery, Value
from django.db.models.functions import Coalesce

from app.cache import cache_delete, cache_get, cache_set
from eveonline.models import EveCorporationContract, EveLocation

# The fallback: the corporation id lives in ``FreightSettings`` and this is
# what it defaults to, and what is used until that row exists.
FREIGHT_CORPORATION_ID = 98705678
FREIGHT_CORPORATION_CACHE_KEY = "freight:corporation_id"
FREIGHT_CORPORATION_CACHE_SECONDS = 300
FREIGHT_CONTRACT_TYPE = "courier"
# The tribe group that hauls freight contracts; its settings switch the
# freight Discord posts on (tribes.TribeGroup.freight_*).
FREIGHT_TRIBE_GROUP_CODE = "supply.freighters"


def freight_corporation_id() -> int:
    """The corporation that freight courier contracts are assigned to.

    Read from ``FreightSettings`` (cached; saving the row clears the cache),
    falling back to ``FREIGHT_CORPORATION_ID`` when there is none.
    """
    cached = cache_get(FREIGHT_CORPORATION_CACHE_KEY)
    if cached is not None:
        return cached
    value = (
        FreightSettings.objects.order_by("pk")
        .values_list("corporation_id", flat=True)
        .first()
    )
    value = FREIGHT_CORPORATION_ID if value is None else int(value)
    cache_set(
        FREIGHT_CORPORATION_CACHE_KEY, value, FREIGHT_CORPORATION_CACHE_SECONDS
    )
    return value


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
                # One query, so a manager never costs an extra round trip.
                assignee_id=Coalesce(
                    Subquery(
                        FreightSettings.objects.order_by("pk").values(
                            "corporation_id"
                        )[:1]
                    ),
                    Value(FREIGHT_CORPORATION_ID),
                ),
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
    alliance_isk_per_m3 = models.BigIntegerField(
        null=True,
        blank=True,
        help_text=(
            "Alliance logistics price per m³ (rate type only). "
            "Empty: the standard price."
        ),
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
        help_text=(
            "Maximum collateral in ISK for standard service, both route "
            "types. Empty: no limit. Alliance logistics has none."
        ),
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
    is_core = models.BooleanField(
        default=True,
        db_default=True,
        help_text="A core route: quoted beside freeform; the pilot pays the cheaper.",
    )
    min_fee_millions = models.FloatField(
        default=0,
        db_default=0,
        help_text="Smallest reward before collateral, in millions (rate type).",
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


class FreightContractCheck(models.Model):
    """The calculator's quote for a courier contract, made when first seen.

    Stored, not recomputed on read: the quote moves with the isotope price
    and the chiefs' settings, so a later quote would misjudge an old
    contract. The verdict (``freight.helpers.reward_check``) compares the
    contract's reward with ``expected_reward`` on read.
    """

    contract_id = models.BigIntegerField(primary_key=True)
    # None when no quote could be made; ``error_code`` says why.
    expected_reward = models.BigIntegerField(null=True, blank=True)
    # core | freeform: which price the quote used.
    kind = models.CharField(max_length=16, blank=True, default="")
    # A FreightQuoteError code (no_path, too_large, ...), or blank.
    error_code = models.CharField(max_length=32, blank=True, default="")
    # The discount code in the contract's description, honoured or not.
    discount_code = models.ForeignKey(
        "freight.FreightDiscountCode",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="contract_checks",
    )
    # What the code took off when the contract was issued (0: not honoured).
    discount_percent = models.PositiveSmallIntegerField(
        default=0, db_default=0
    )
    discount = models.BigIntegerField(default=0, db_default=0)
    # The reward reached the Express quote, tagged EXPRESS or not: the
    # contract is Express by its price (``contract_kind``).
    express = models.BooleanField(default=False, db_default=False)
    computed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Contract {self.contract_id} reward check"


class FreightPricingSettings(models.Model):
    """The one row of freeform pricing inputs. Chiefs edit it on the site.

    Read it with :meth:`load`; the seed migration creates it.
    """

    jfc_level = models.PositiveSmallIntegerField(
        default=4, help_text="Jump Fuel Conservation level."
    )
    jf_level = models.PositiveSmallIntegerField(
        default=4, help_text="Jump Freighters level."
    )
    jdc_level = models.PositiveSmallIntegerField(
        default=5, help_text="Jump Drive Calibration level."
    )
    base_fuel_per_ly = models.PositiveIntegerField(
        default=10_000, help_text="Isotopes per LY before skills."
    )
    cyno_fee_millions = models.FloatField(
        default=7.5, help_text="Charged per jump (one cyno each)."
    )
    highsec_gate_fee_millions = models.FloatField(
        default=10, help_text="Charged per highsec gate into a hub."
    )
    hauler_pay_millions = models.FloatField(
        default=25, help_text="Paid to the hauler per trip."
    )
    capacity_m3 = models.PositiveIntegerField(
        default=350_000, help_text="Jump freighter cargo per trip."
    )
    charge_return_leg = models.BooleanField(
        default=True,
        help_text="Freeform quotes also pay the fuel to fly home.",
    )
    corporation_free_collateral = models.BigIntegerField(
        default=5_000_000_000,
        help_text="Corporation service: collateral carried free.",
    )
    corporation_collateral_modifier = models.FloatField(
        default=0.005,
        help_text="Corporation service: rate on collateral above the free part.",
    )
    standard_collateral_modifier = models.FloatField(
        default=0.01, help_text="Standard service: rate on all collateral."
    )
    highsec_collateral_modifier = models.FloatField(
        default=0.01,
        help_text="Smallest collateral rate on a freeform path through highsec gates.",
    )
    standard_max_collateral = models.BigIntegerField(
        null=True,
        blank=True,
        default=10_000_000_000,
        help_text="Standard service collateral limit. Empty: no limit.",
    )
    express_fee_millions = models.FloatField(
        default=150, help_text="Added to the reward of an Express contract."
    )
    express_expiration_days = models.PositiveSmallIntegerField(
        default=1, help_text="Days an Express contract can be accepted."
    )
    express_days_to_complete = models.PositiveSmallIntegerField(
        default=1, help_text="Days to deliver an Express contract."
    )
    show_savings = models.BooleanField(
        default=True,
        db_default=True,
        help_text="Show the saved-vs-PushX and Black Frog rows in checkout.",
    )
    pushx_base_millions = models.FloatField(
        default=200, db_default=200, help_text="PushX JF base price."
    )
    pushx_per_system_millions = models.FloatField(
        default=100,
        db_default=100,
        help_text="PushX JF price per lowsec or nullsec system on the way.",
    )
    pushx_express_millions = models.FloatField(
        default=200,
        db_default=200,
        help_text="PushX rush fee, added to its price on an Express quote.",
    )
    blackfrog_express_millions = models.FloatField(
        default=0,
        db_default=0,
        help_text="Black Frog rush fee, added to its price on an Express quote.",
    )
    # Black Frog's jump freighter prices (red-frog.org/api/quote), by
    # collateral tier and jumps: one jump is 10 LY or less.
    blackfrog_1jump_1b_millions = models.FloatField(
        default=250, db_default=250
    )
    blackfrog_1jump_4b_millions = models.FloatField(
        default=325, db_default=325
    )
    blackfrog_1jump_10b_millions = models.FloatField(
        default=450, db_default=450
    )
    blackfrog_2jump_1b_millions = models.FloatField(
        default=375, db_default=375
    )
    blackfrog_2jump_4b_millions = models.FloatField(
        default=450, db_default=450
    )
    blackfrog_2jump_10b_millions = models.FloatField(
        default=575, db_default=575
    )
    blackfrog_max_m3 = models.PositiveIntegerField(
        default=340_000,
        db_default=340_000,
        help_text="Largest Black Frog load; above it there is no comparison.",
    )
    updated_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "freight pricing settings"
        verbose_name_plural = "freight pricing settings"

    def __str__(self):
        return "Freight pricing settings"

    @classmethod
    def load(cls) -> "FreightPricingSettings":
        row = cls.objects.order_by("pk").first()
        if row is None:
            row = cls.objects.create()
        return row


class FreightSettings(models.Model):
    """The one row of freight service settings. Freighter chiefs edit it.

    Read it with :meth:`load`. The corporation id is what freight courier
    contracts are assigned to (``freight_corporation_id``); the defaults
    pre-fill a new route; the disclaimer shows under the quote calculator.
    """

    DISCLAIMER_MAX_LENGTH = 1000

    corporation_id = models.BigIntegerField(
        default=FREIGHT_CORPORATION_ID,
        help_text="The corporation freight courier contracts go to.",
    )
    default_max_m3 = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Max volume a new route starts with. Empty: no limit.",
    )
    default_max_collateral = models.BigIntegerField(
        null=True,
        blank=True,
        help_text="Max collateral a new route starts with. Empty: no limit.",
    )
    default_expiration_days = models.PositiveSmallIntegerField(
        default=3,
        help_text="Days a new route's contract can be accepted.",
    )
    default_days_to_complete = models.PositiveSmallIntegerField(
        default=3,
        help_text="Days a new route's contract has to be delivered.",
    )
    quote_disclaimer = models.TextField(
        max_length=DISCLAIMER_MAX_LENGTH,
        blank=True,
        default="",
        help_text="Shown under the quote calculator.",
    )
    # The Ships tab (docs/freight/ships.md). db_default so the previous
    # release's inserts work during the deploy.
    ships_hauler_limit = models.BigIntegerField(
        default=2_000_000_000,
        db_default=2_000_000_000,
        help_text="ISK of ships a new hauler can carry at once.",
    )
    ships_program_limit = models.BigIntegerField(
        default=10_000_000_000,
        db_default=10_000_000_000,
        help_text="ISK of ships on the way at once, all haulers together.",
    )
    ships_fee_per_m3 = models.PositiveIntegerField(
        default=50,
        db_default=50,
        help_text="ISK a pilot pays per m³ of assembled ship.",
    )
    ships_deliver_days = models.PositiveSmallIntegerField(
        default=3,
        db_default=3,
        help_text="Days after leaving that the ships are due.",
    )
    updated_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "freight settings"
        verbose_name_plural = "freight settings"

    def __str__(self):
        return "Freight settings"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        cache_delete(FREIGHT_CORPORATION_CACHE_KEY)

    def delete(self, *args, **kwargs):
        result = super().delete(*args, **kwargs)
        cache_delete(FREIGHT_CORPORATION_CACHE_KEY)
        return result

    @classmethod
    def load(cls) -> "FreightSettings":
        row = cls.objects.order_by("pk").first()
        if row is None:
            row = cls.objects.create()
        return row


class FreightChangeLog(models.Model):
    """Who changed a route or the settings, when, and what it was before.

    One row per changed field (``old_value``/``new_value`` are text), or one
    row for a route added or removed (``field`` blank).
    """

    class Target(models.TextChoices):
        ROUTE = "route", "Route"
        SETTINGS = "settings", "Settings"

    class Action(models.TextChoices):
        CREATED = "created", "Created"
        CHANGED = "changed", "Changed"
        DELETED = "deleted", "Deleted"

    user = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    target = models.CharField(max_length=16, choices=Target.choices)
    # The route id at the time; the route may be gone, so no foreign key.
    target_id = models.BigIntegerField(null=True, blank=True)
    target_label = models.CharField(max_length=255, blank=True, default="")
    action = models.CharField(max_length=16, choices=Action.choices)
    field = models.CharField(max_length=64, blank=True, default="")
    old_value = models.TextField(blank=True, default="")
    new_value = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.target} {self.action} {self.field}".strip()


class FreightSystem(models.Model):
    """A solar system in the delivery bank. Any pair of them can be quoted."""

    class Source(models.TextChoices):
        WARZONE = "warzone", "Warzone"
        HUB = "hub", "Trade hub"
        MANUAL = "manual", "Added by a chief"

    solar_system_id = models.BigIntegerField(unique=True)
    name = models.CharField(max_length=128)
    security = models.FloatField(null=True, blank=True)
    region_name = models.CharField(max_length=128, blank=True, default="")
    x = models.FloatField(null=True, blank=True)
    y = models.FloatField(null=True, blank=True)
    z = models.FloatField(null=True, blank=True)
    source = models.CharField(
        max_length=16, choices=Source.choices, default=Source.MANUAL
    )
    active = models.BooleanField(default=True)
    # Hubs only: the lowsec system a jump freighter lands in, and the
    # highsec gates from there to the hub.
    gate_exit_system_id = models.BigIntegerField(null=True, blank=True)
    # When the daily sync last loaded this system's NPC stations (once).
    stations_synced_at = models.DateTimeField(null=True, blank=True)
    gate_jumps = models.PositiveSmallIntegerField(null=True, blank=True)
    added_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.solar_system_id})"

    @property
    def is_highsec(self) -> bool:
        # EVE shows security rounded to one decimal: 0.45 and up is highsec.
        return self.security is not None and self.security >= 0.45

    @property
    def has_position(self) -> bool:
        return None not in (self.x, self.y, self.z)


class FreightBlockedStationType(models.Model):
    """An NPC station model haulers won't dock a jump freighter at."""

    type_id = models.BigIntegerField(unique=True, null=True, blank=True)
    name = models.CharField(max_length=128, unique=True)
    note = models.CharField(max_length=128, blank=True, default="")
    active = models.BooleanField(default=True)
    added_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return str(self.name)


class FreightServiceCorporation(models.Model):
    """A corporation whose corporation contracts get corporation service:
    hauled at cost (fuel, cynos and gates, no hauler pay)."""

    corporation_id = models.BigIntegerField(unique=True)
    name = models.CharField(max_length=255)
    ticker = models.CharField(max_length=16, blank=True, default="")
    added_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return str(self.name)


class FreightDiscountCode(models.Model):
    """A percentage off the whole reward, for a limited time.

    The code, percentage and routes are fixed once made, so past usage
    always means the same thing. Only ``active`` and ``last_day`` change,
    each change is logged (``FreightDiscountCodeEvent``), and codes are
    never deleted. The rules live in ``freight.helpers.discounts``.
    """

    code = models.CharField(max_length=20, unique=True)
    percent = models.PositiveSmallIntegerField()
    # The last day it can be used, in EVE time (inclusive).
    last_day = models.DateField()
    all_routes = models.BooleanField(default=True)
    # Used when not all_routes: the code covers these one-way lanes.
    routes = models.ManyToManyField(
        EveFreightRoute, blank=True, related_name="discount_codes"
    )
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return str(self.code)


class FreightDiscountCodeEvent(models.Model):
    """Who made, switched or re-dated a discount code, and when."""

    class Action(models.TextChoices):
        CREATED = "created", "Created"
        ENABLED = "enabled", "Switched on"
        DISABLED = "disabled", "Switched off"
        LAST_DAY = "last_day", "Last day changed"

    code = models.ForeignKey(
        FreightDiscountCode, on_delete=models.CASCADE, related_name="events"
    )
    action = models.CharField(max_length=16, choices=Action.choices)
    user = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    old_last_day = models.DateField(null=True, blank=True)
    new_last_day = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        return f"{self.code_id}: {self.action}"


class FreightDiscountQuote(models.Model):
    """A pilot opened the contract instructions with a code applied."""

    code = models.ForeignKey(
        FreightDiscountCode, on_delete=models.CASCADE, related_name="quotes"
    )
    # Null: signed out.
    user = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    origin_location_id = models.BigIntegerField()
    destination_location_id = models.BigIntegerField()
    m3 = models.BigIntegerField(default=0)
    collateral = models.BigIntegerField(default=0)
    reward = models.BigIntegerField(default=0)
    discount = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.code_id} quoted at {self.reward}"


class ShipHauler(models.Model):
    """A pilot who offered to carry other pilots' ships in a capital.

    A freight manager checks the first offer; from then on the hauler offers
    runs without asking. ``max_value`` is their own limit; empty means the
    limit new haulers get (``FreightSettings.ships_hauler_limit``).
    """

    class Status(models.TextChoices):
        CHECKING = "checking", "Waiting for a check"
        APPROVED = "approved", "Approved"
        DECLINED = "declined", "Declined"
        REMOVED = "removed", "Removed"

    user = models.OneToOneField(
        "auth.User", on_delete=models.CASCADE, related_name="ship_hauler"
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.CHECKING
    )
    max_value = models.BigIntegerField(null=True, blank=True)
    decided_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Ship hauler {self.user_id} ({self.status})"


class ShipRun(models.Model):
    """One trip of a capital that takes other pilots' ships along.

    Pilots only ever see the day it leaves. The hauler never types a time or
    a route, so there is none to leak. A hauler has one live run at a time;
    ``freight.ships`` keeps that under its lock (MySQL has no conditional
    constraint).
    """

    class Status(models.TextChoices):
        CHECKING = "checking", "Waiting for a freight manager"
        OPEN = "open", "Taking bookings"
        CLOSED = "closed", "Bookings stopped"
        ARRIVED = "arrived", "Arrived"
        DONE = "done", "Done"
        CANCELLED = "cancelled", "Cancelled"

    LOADING = (Status.OPEN, Status.CLOSED)
    LIVE = (Status.CHECKING, Status.OPEN, Status.CLOSED, Status.ARRIVED)

    hauler = models.ForeignKey(
        ShipHauler, on_delete=models.CASCADE, related_name="runs"
    )
    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="ship_runs",
    )
    ship_type_id = models.IntegerField()
    ship_name = models.CharField(max_length=255)
    bay_m3 = models.BigIntegerField()
    origin = models.ForeignKey(
        "eveonline.EveLocation", on_delete=models.PROTECT, related_name="+"
    )
    destination = models.ForeignKey(
        "eveonline.EveLocation", on_delete=models.PROTECT, related_name="+"
    )
    leaves_on = models.DateField()
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.CHECKING
    )
    created_at = models.DateTimeField(auto_now_add=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["status", "leaves_on"])]

    def __str__(self):
        return f"Ship run {self.pk} by {self.character_id} ({self.status})"


class ShipBooking(models.Model):
    """One character's ships on a run: one contract out, one back.

    It counts against the hauler's and the program's limits from the moment
    it is booked until it is delivered or cancelled.
    """

    class Status(models.TextChoices):
        BOOKED = "booked", "Contract to send"
        SENT = "sent", "Contract sent"
        ON_BOARD = "on_board", "On board"
        RETURNED = "returned", "Contract to accept"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    # Holding room, in the order it happens.
    HOLDING = (
        Status.BOOKED,
        Status.SENT,
        Status.ON_BOARD,
        Status.RETURNED,
    )
    WITH_HAULER = (Status.ON_BOARD, Status.RETURNED)

    class Problem(models.TextChoices):
        """Why the hauler shouldn't accept the contract."""

        NONE = "", "None"
        SHIPS = "ships", "Holds other ships than booked"
        PRICE = "price", "Asks for ISK"
        CARGO = "cargo", "Holds cargo that isn't allowed"
        VALUE = "value", "Puts the hauler over the limit"
        WANTS = "wants", "Asks for items"
        PLACE = "place", "Is somewhere else"

    run = models.ForeignKey(
        ShipRun, on_delete=models.CASCADE, related_name="bookings"
    )
    pilot = models.ForeignKey(
        "auth.User", on_delete=models.CASCADE, related_name="ship_bookings"
    )
    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="ship_bookings",
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.BOOKED
    )
    # What the pilot pays on delivery, fixed when they book.
    fee = models.BigIntegerField()
    value = models.BigIntegerField()
    m3 = models.BigIntegerField()
    # What the contract holds, once read: cargo can be worth more than the
    # ships did when booked, and the larger of the two counts.
    contents_value = models.BigIntegerField(null=True, blank=True)
    # EveCharacterContract ids. No foreign keys: mirrors are pruned.
    contract_id = models.BigIntegerField(null=True, blank=True)
    return_contract_id = models.BigIntegerField(null=True, blank=True)
    problem = models.CharField(
        max_length=16, choices=Problem.choices, blank=True, default=""
    )
    # The ships the wrong contract holds, or the cargo, in words.
    problem_detail = models.CharField(max_length=255, blank=True, default="")
    # The contract was read and holds what was booked.
    contract_checked = models.BooleanField(default=False)
    ticket = models.ForeignKey(
        "help_tickets.HelpTicket",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    ticket_message_id = models.BigIntegerField(null=True, blank=True)
    help_asked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["pilot", "status"]),
        ]

    def __str__(self):
        return f"Ship booking {self.pk} ({self.status})"

    @property
    def held_value(self) -> int:
        """What it counts for against the limits."""
        return max(self.value, self.contents_value or 0)


class ShipBookingItem(models.Model):
    """One ship of a booking, as it was when booked."""

    booking = models.ForeignKey(
        ShipBooking, on_delete=models.CASCADE, related_name="items"
    )
    item_id = models.BigIntegerField(db_index=True)
    type_id = models.IntegerField()
    name = models.CharField(max_length=255)
    value = models.BigIntegerField()
    m3 = models.BigIntegerField()
    fee = models.BigIntegerField()

    def __str__(self):
        return str(self.name)


class ShipHaulWait(models.Model):
    """A pilot who asked to be told when ships can move: a hauler on a
    route, or room under the program limit (no route)."""

    user = models.ForeignKey(
        "auth.User", on_delete=models.CASCADE, related_name="ship_haul_waits"
    )
    origin = models.ForeignKey(
        "eveonline.EveLocation",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="+",
    )
    destination = models.ForeignKey(
        "eveonline.EveLocation",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user_id} waits for a hauler"
