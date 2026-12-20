from django.core.exceptions import ValidationError
from django.db import models

from app.models import MinmatarSoftDeleteModel
from safedelete.config import SOFT_DELETE


class EveAlliance(models.Model):
    """Alliance model"""

    alliance_id = models.IntegerField(unique=True)
    name = models.CharField(max_length=255, blank=True)
    ticker = models.CharField(max_length=255, blank=True)
    # From ESI, refreshed daily (refresh_alliance_executors). The CEO of this
    # corporation is the alliance's executor (agent MCP executor tools).
    executor_corporation_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        indexes = [models.Index(fields=["name"])]

    def __str__(self):
        return str(self.name)


class EveLocation(MinmatarSoftDeleteModel):
    """An alliance location for freight, market or staging"""

    location_id = models.BigIntegerField(primary_key=True)
    location_name = models.CharField(max_length=255)
    solar_system_id = models.BigIntegerField()
    solar_system_name = models.CharField(max_length=255)
    short_name = models.CharField(max_length=32)
    region_id = models.BigIntegerField(null=True)
    is_structure = models.BooleanField(
        default=False,
        help_text="True if location_id is an Upwell structure (use structure markets API). False for NPC station (use region orders API).",
    )
    market_active = models.BooleanField(default=False)
    prices_active = models.BooleanField(default=False)
    price_baseline = models.BooleanField(
        default=False,
        help_text="At most one location may be the price baseline. "
        "Used as the reference for markup calculations.",
    )
    freight_active = models.BooleanField(
        default=False,
        help_text=(
            "Turning this off also disables freight routes "
            "to and from this location."
        ),
    )
    fleets_active = models.BooleanField(
        default=False,
        db_default=False,
        help_text="Location may be selected as fleet form-up on the schedule.",
    )
    staging_active = models.BooleanField(
        default=False,
        help_text="At most one location may be the active staging system.",
    )
    deployment_active = models.BooleanField(
        default=False,
        db_default=False,
        help_text="A staging the alliance is deployed to, next to the home "
        "staging. Only one deployment runs at a time: the site and the admin "
        "refuse a second one.",
    )
    deployment_campaign = models.ForeignKey(
        "campaigns.Campaign",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deployment_locations",
        help_text="The campaign this deployment serves. Only alliance "
        "members and the campaign's own members see a linked deployment.",
    )
    industry_delivery = models.BooleanField(
        default=False,
        db_default=False,
        help_text="Industry orders can deliver here.",
    )
    dock_access = models.JSONField(
        default=list,
        db_default=[],
        blank=True,
        help_text="Who can dock: a list of {kind: corporation|alliance, id, "
        "name, ticker}. Empty means anyone in the alliance.",
    )
    freight_route_active = models.BooleanField(
        default=False,
        db_default=False,
        help_text="On a freight run but not a delivery point, such as a "
        "midpoint or an office. Shown as a Freight route tag; routes are not "
        "touched.",
    )
    market_categories = models.JSONField(
        default=list,
        blank=True,
        help_text="Fitting tags that qualify sell-order fittings at this location (ANY match).",
    )
    # Structure browser (additive). Filled when a pilot's submission is
    # approved; older rows leave them empty.
    type_id = models.IntegerField(
        null=True,
        blank=True,
        help_text="EVE type of the structure or station (Fortizar, Sotiyo, ...).",
    )
    description = models.TextField(blank=True, default="", db_default="")
    fitting_text = models.TextField(
        blank=True,
        default="",
        db_default="",
        help_text="The last ship scan pasted for this structure.",
    )
    fitting = models.JSONField(
        default=list,
        db_default=[],
        blank=True,
        help_text="Parsed modules from fitting_text: name, type_id, slot.",
    )
    fitting_scanned_at = models.DateTimeField(null=True, blank=True)
    # What a ship scan can't show. Empty uses the alliance freeport default
    # (industry.helpers.reported_facilities).
    industry_facility_tax = models.FloatField(
        null=True,
        blank=True,
        help_text="Corporation tax on manufacturing, reaction and science "
        "jobs, as a fraction (0.0075 = 0.75%). Empty uses the freeport "
        "default.",
    )
    reprocessing_tax = models.FloatField(
        null=True,
        blank=True,
        help_text="Corporation reprocessing tax, as a fraction "
        "(0.025 = 2.5%). Empty uses the freeport default.",
    )
    reinforce_hour = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="EVE time hour (0-23) the structure comes out of reinforcement.",
    )
    AUDIENCE_PUBLIC = "public"
    AUDIENCE_ALLIANCE = "alliance"
    AUDIENCE_GROUPS = "groups"
    AUDIENCE_CHOICES = (
        (AUDIENCE_PUBLIC, "Everyone"),
        (AUDIENCE_ALLIANCE, "The alliance"),
        (AUDIENCE_GROUPS, "Only some groups"),
    )
    audience = models.CharField(
        max_length=16,
        choices=AUDIENCE_CHOICES,
        default=AUDIENCE_PUBLIC,
        db_default=AUDIENCE_PUBLIC,
    )
    good_for = models.JSONField(
        default=list,
        db_default=[],
        blank=True,
        help_text="Hand-picked uses: industry, clones, logistics.",
    )
    added_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["price_baseline"],
                condition=models.Q(price_baseline=True)
                & models.Q(deleted__isnull=True),
                name="unique_price_baseline_location",
            ),
            models.UniqueConstraint(
                fields=["staging_active"],
                condition=models.Q(staging_active=True)
                & models.Q(deleted__isnull=True),
                name="unique_active_staging_location",
            ),
        ]

    def _clear_operational_flags_for_soft_delete(self) -> None:
        self.price_baseline = False
        self.market_active = False
        self.prices_active = False
        self.freight_active = False
        self.fleets_active = False
        self.staging_active = False
        self.industry_delivery = False

    def delete(self, force_policy=None, **kwargs):
        policy = (
            self._safedelete_policy if force_policy is None else force_policy
        )
        if policy == SOFT_DELETE:
            self._clear_operational_flags_for_soft_delete()
        return super().delete(force_policy=force_policy, **kwargs)

    @staticmethod
    def coerce_market_categories(raw):
        # Circular import: fittings.models imports EveLocation from this module.
        # pylint: disable=import-outside-toplevel
        from fittings.models import FittingTag

        if raw is None:
            return []
        if not isinstance(raw, list):
            raise ValidationError("market_categories must be a list")
        allowed = {choice.value for choice in FittingTag}
        seen = set()
        out = []
        for item in raw:
            if not isinstance(item, str):
                raise ValidationError("each market category must be a string")
            if item not in allowed:
                raise ValidationError(f"invalid market category: {item!r}")
            if item not in seen:
                seen.add(item)
                out.append(item)
        out.sort()
        return out

    def clean(self):
        try:
            self.market_categories = self.coerce_market_categories(
                self.market_categories
            )
        except ValidationError as exc:
            raise ValidationError(
                {"market_categories": list(exc.messages)}
            ) from exc

        if self.price_baseline:
            dup = (
                EveLocation.objects.filter(price_baseline=True)
                .exclude(pk=self.pk)
                .first()
            )
            if dup:
                raise ValidationError(
                    f"Only one location can be the price baseline. "
                    f'"{dup.location_name}" already has it enabled.'
                )

        if self.staging_active:
            dup = (
                EveLocation.objects.filter(staging_active=True)
                .exclude(pk=self.pk)
                .first()
            )
            if dup:
                raise ValidationError(
                    f"Only one location can be the active staging system. "
                    f'"{dup.location_name}" already has it enabled.'
                )

    def save(self, *args, **kwargs):
        self.market_categories = self.coerce_market_categories(
            self.market_categories
        )
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.location_name)
