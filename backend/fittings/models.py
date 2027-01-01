import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction

from app.links import doctrine_url
from app.models import MinmatarSoftDeleteModel
from eveonline.models import EveLocation
from eveuniverse.models import EveType
from fittings.eft import parse_eft_header
from fittings.capital_order import CapitalOrder
from fittings.variant import DoctrineVariant
from fittings.fleet_role import FleetRole
from fittings.known_fitting import KnownFitting


class FittingTag(models.TextChoices):
    HIGHSEC = "highsec", "Highsec"
    NULLSEC = "nullsec", "Nullsec"
    FACTION_WARFARE = "faction_warfare", "Faction warfare"
    NANOGANG = "nanogang", "Nanogang"
    FLEET_COMPOSITION = "fleet_composition", "Fleet Composition"
    NEW_PLAYER_FRIENDLY = "new_player_friendly", "New Player Friendly"
    CAPITALS = "capitals", "Capitals"
    COMMAND_BURSTS = "command_bursts", "Command Bursts"
    INDUSTRY = "industry", "Industry"
    ESCAPE_FRIGATE = "escape_frigate", "Escape Frigate"
    # What the pilot does with it (with FACTION_WARFARE, FLEET_COMPOSITION,
    # CAPITALS and INDUSTRY above): the areas of the fittings page.
    SOLO = "solo", "Solo"
    SMALL_GANG = "small_gang", "Small gang"
    EXPLORATION = "exploration", "Exploration"
    # How it is flown (with COMMAND_BURSTS and ESCAPE_FRIGATE above).
    BRAWL = "brawl", "Brawl"
    KITE = "kite", "Kite"
    SCRAM_KITE = "scram_kite", "Scram kite"
    LONG_RANGE = "long_range", "Long range"
    TACKLE = "tackle", "Tackle"
    ELECTRONIC_WARFARE = "electronic_warfare", "Electronic warfare"
    LOGISTICS = "logistics", "Remote repair"
    AREA_DAMAGE = "area_damage", "Area damage"
    BATTLEFIELD_POINTS = "battlefield_points", "Battlefield points"
    FARMING = "farming", "Plex farming"
    HUNTING = "hunting", "Hunting"
    BOMBING = "bombing", "Bombing"
    BASHING = "bashing", "Bashing"
    CYNO = "cyno", "Cyno"
    ENTOSIS = "entosis", "Entosis"
    CARRIER = "carrier", "Carrier"
    ANTI_CAPITAL = "anti_capital", "Anti-capital"
    ANTI_SUBCAPITAL = "anti_subcapital", "Anti-subcapital"
    TRIAGE = "triage", "Triage"
    MINING = "mining", "Mining"
    MINING_BOOSTS = "mining_boosts", "Mining boosts"
    SCANNING = "scanning", "Scanning"
    PVE = "pve", "PVE"


# The areas of the fittings page, in its order. A fit can be in several.
FITTING_AREAS = (
    FittingTag.SOLO,
    FittingTag.FACTION_WARFARE,
    FittingTag.SMALL_GANG,
    FittingTag.FLEET_COMPOSITION,
    FittingTag.CAPITALS,
    FittingTag.INDUSTRY,
    FittingTag.EXPLORATION,
    FittingTag.PVE,
)
# How a fit is flown. The page shows one: the first of these it has.
FITTING_STYLES = (
    FittingTag.BRAWL,
    FittingTag.KITE,
    FittingTag.SCRAM_KITE,
    FittingTag.LONG_RANGE,
    FittingTag.TACKLE,
    FittingTag.ELECTRONIC_WARFARE,
    FittingTag.LOGISTICS,
    FittingTag.COMMAND_BURSTS,
    FittingTag.AREA_DAMAGE,
    FittingTag.BATTLEFIELD_POINTS,
    FittingTag.FARMING,
    FittingTag.HUNTING,
    FittingTag.BOMBING,
    FittingTag.BASHING,
    FittingTag.CYNO,
    FittingTag.ENTOSIS,
    FittingTag.ESCAPE_FRIGATE,
    FittingTag.CARRIER,
    FittingTag.ANTI_CAPITAL,
    FittingTag.ANTI_SUBCAPITAL,
    FittingTag.TRIAGE,
    FittingTag.MINING,
    FittingTag.MINING_BOOSTS,
    FittingTag.SCANNING,
)


DOCTRINE_TYPE_EXPERIMENTAL = "experimental"
DOCTRINE_TYPE_NON_STRATEGIC = "non_strategic"
DOCTRINE_TYPE_STRATEGIC = "strategic"
DOCTRINE_TYPE_CAPITAL = "capital"

PROTECTION_TIER_NON_STRATEGIC = "non_strategic"
PROTECTION_TIER_STRATEGIC = "strategic"

# Scalar fields that define “the fit” for versioning (DB columns on EveFitting).
EVE_FITTING_VERSIONED_SCALAR_FIELDS = (
    "eft_format",
    "description",
    "aliases",
    "minimum_pod",
    "recommended_pod",
)

FITTING_CAPABILITY_CHOICES = [
    (c, c)
    for c in (
        "DPS",
        "Logistics",
        "Links",
        "Support",
        "Capacitor Warfare",
        "Electronic Warfare",
        "Tackle",
        "Recon",
        "Dreads",
        "Carriers",
    )
]

# Versioned payload fields including tags (slug lists in change-request JSON).
EVE_FITTING_VERSIONED_FIELDS = EVE_FITTING_VERSIONED_SCALAR_FIELDS + ("tags",)

EVE_DOCTRINE_VERSIONED_FIELDS = ("name", "type", "description")


def _eve_fitting_versioned_field_equal(field: str, old_val, new_val) -> bool:
    if field == "tags":
        old_list = old_val if isinstance(old_val, list) else []
        new_list = new_val if isinstance(new_val, list) else []
        return sorted(old_list) == sorted(new_list)
    return (old_val or "") == (new_val or "")


def _eve_doctrine_scalar_equal(field: str, old_val, new_val) -> bool:
    return (old_val or "") == (new_val or "")


# Doctrine fitting roles in display order. Utility holds ships a fleet
# brings a few of regardless of doctrine size: cynos, boosters, scouts.
# Alts holds the hulls a pilot flies on alt accounts next to their main
# (boxers). Capitals holds the dreadnoughts, carriers and FAX a doctrine
# brings.
DOCTRINE_FITTING_ROLES = (
    "primary",
    "secondary",
    "support",
    "utility",
    "alts",
    "capitals",
)
# The "secondary" role is shown as Academy: only Minmatar Fleet Academy pilots
# fly these fits. The stored key stays "secondary" (API field names and
# released desktop apps read it).
ACADEMY_ROLE = "secondary"
CAPITALS_ROLE = "capitals"
DOCTRINE_FITTING_ROLE_LABELS = {
    "primary": "Core",
    ACADEMY_ROLE: "Academy",
    "support": "Support",
    "utility": "Utility",
    "alts": "Alts",
    "capitals": "Capitals",
}


def placements_of(doctrine, variant=DoctrineVariant.OPEN):
    """The doctrine's own list, which is also its Open one, or its Navy list.
    Each has its own roles; a ship in both alike is one row."""
    other = (
        DoctrineVariant.OPEN
        if variant == DoctrineVariant.NAVY
        else DoctrineVariant.NAVY
    )
    if doctrine.pk is None:
        return EveDoctrineFitting.objects.none()
    return EveDoctrineFitting.objects.filter(doctrine=doctrine).exclude(
        variant=other
    )


def composition_snapshot_for_doctrine(
    doctrine, variant=DoctrineVariant.OPEN
) -> dict:
    """Snapshot fitting ids per role for a doctrine."""
    composition = {role: [] for role in DOCTRINE_FITTING_ROLES}
    for row in placements_of(doctrine, variant).values("role", "fitting_id"):
        role = row["role"]
        if role in composition:
            composition[role].append(row["fitting_id"])
    for role, fitting_ids in composition.items():
        fitting_ids.sort()
    return composition


def navy_composition_for_doctrine(doctrine) -> dict:
    """Its Navy list. Empty without a Navy variant."""
    if not doctrine.navy_variant:
        return {}
    return composition_snapshot_for_doctrine(doctrine, DoctrineVariant.NAVY)


def _choices_by_fitting(
    doctrine, column: str, variant=DoctrineVariant.OPEN
) -> dict:
    """What reviewers set in one column, by fitting id: ``{"439": "damage"}``.
    The ids are text because change requests store this as JSON."""
    return {
        str(fitting_id): choice
        for fitting_id, choice in placements_of(doctrine, variant)
        .exclude(**{column: ""})
        .order_by("fitting_id", "role")
        .values_list("fitting_id", column)
    }


def fleet_roles_for_doctrine(doctrine) -> dict:
    return _choices_by_fitting(doctrine, "fleet_role")


def navy_fleet_roles_for_doctrine(doctrine) -> dict:
    if not doctrine.navy_variant:
        return {}
    return _choices_by_fitting(doctrine, "fleet_role", DoctrineVariant.NAVY)


def capital_order_for_doctrine(doctrine) -> dict:
    return _choices_by_fitting(doctrine, "capital_order")


def default_variants_for_doctrine(doctrine) -> dict:
    """The editors' choices at the places it is still flown from."""
    chosen = doctrine.default_variants or {}
    return {
        str(pk): chosen[str(pk)]
        for pk in location_ids_for_doctrine(doctrine)
        if str(pk) in chosen
    }


def location_ids_for_doctrine(doctrine) -> list:
    return sorted(doctrine.locations.values_list("pk", flat=True))


class RecordedSaveMixin:
    """The change history records a save in the same transaction, so a save
    that can't be recorded isn't made (fittings/revision_signals.py)."""

    @transaction.atomic
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)


class EveFittingTag(models.Model):
    """Closed vocabulary of fitting tags (seeded from FittingTag choices)."""

    slug = models.SlugField(max_length=64, unique=True)
    label = models.CharField(max_length=64)

    class Meta:
        ordering = ["slug"]

    def __str__(self):
        return str(self.label)


class EveFitting(MinmatarSoftDeleteModel):
    """
    Model for storing fittings
    """

    name = models.CharField(max_length=255)
    ship_id = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    description = models.TextField()
    # comma separated list of aliases
    # e.g [FL33T] Tornado, [NVY-30] Tornado
    aliases = models.TextField(blank=True, null=True)

    # Stable app/guide catalog key (not versioned with EFT content).
    known_key = models.CharField(
        max_length=64,
        choices=KnownFitting.choices,
        blank=True,
        null=True,
        help_text="Optional system meaning, e.g. guide.fw-cruiser.omen-kite-pulse.",
    )

    # The Fleet Roles guide whose ship card for this hull opens this fit.
    # Not versioned with EFT content, like known_key.
    fleet_role = models.CharField(
        max_length=32,
        choices=FleetRole.choices,
        blank=True,
        null=True,
        help_text=(
            "Shows this fit on that Fleet Roles guide's card for its hull "
            "(View fitting, View skill plan). One fit per hull in each role."
        ),
    )

    # fitting info
    eft_format = models.TextField()
    latest_version = models.CharField(max_length=255, blank=True)

    minimum_pod = models.TextField(blank=True)
    recommended_pod = models.TextField(blank=True)
    # Fleet job this fit does. Blank: the capability engine classifies it
    # from the EFT and doctrine roles (capabilities.engine.requirements).
    capability = models.CharField(
        max_length=32,
        choices=FITTING_CAPABILITY_CHOICES,
        blank=True,
        default="",
        help_text="Leave blank to classify automatically from the fit.",
    )
    pods = models.ManyToManyField(
        "EveFittingPod",
        blank=True,
        related_name="fittings",
    )
    tags = models.ManyToManyField(
        EveFittingTag,
        blank=True,
        related_name="fittings",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["name"],
                condition=models.Q(deleted__isnull=True),
                name="unique_evefitting_name_not_deleted",
            ),
            models.UniqueConstraint(
                fields=["known_key"],
                condition=models.Q(deleted__isnull=True)
                & models.Q(known_key__isnull=False),
                name="unique_evefitting_known_key_not_deleted",
            ),
            models.UniqueConstraint(
                fields=["fleet_role", "ship_id"],
                condition=models.Q(deleted__isnull=True)
                & models.Q(fleet_role__isnull=False),
                name="unique_evefitting_fleet_role_ship_not_deleted",
            ),
        ]

    def __str__(self):
        return str(self.name)

    @staticmethod
    def coerce_tags(raw):
        """Validate tags and return a sorted list of unique allowed slug values."""
        if raw is None:
            return []
        if not isinstance(raw, list):
            raise ValidationError("tags must be a list")
        allowed = {c.value for c in FittingTag}
        seen = set()
        out = []
        for item in raw:
            if not isinstance(item, str):
                raise ValidationError("each tag must be a string")
            if item not in allowed:
                raise ValidationError(f"invalid fitting tag: {item!r}")
            if item not in seen:
                seen.add(item)
                out.append(item)
        out.sort()
        return out

    def tag_slugs(self) -> list[str]:
        """Sorted list of related EveFittingTag slugs."""
        if self.pk is None:
            return []
        # .all(), so a prefetched list of fittings needs no query each.
        return sorted(tag.slug for tag in self.tags.all())

    @staticmethod
    def known_key_in_use(known_key: str, *, exclude_pk=None) -> bool:
        """True if an active fit or pending create already owns this catalog key."""
        if not known_key:
            return False
        active = EveFitting.objects.filter(known_key=known_key)
        if exclude_pk:
            active = active.exclude(pk=exclude_pk)
        if active.exists():
            return True
        pending_create = EveFitting.all_objects.filter(
            known_key=known_key,
            deleted__isnull=False,
            change_requests__status=ChangeRequestStatus.PENDING,
            change_requests__change_kind="fitting_create",
        )
        if exclude_pk:
            pending_create = pending_create.exclude(pk=exclude_pk)
        return pending_create.exists()

    def set_tag_slugs(self, raw, *, write_history: bool = True):
        """
        Replace M2M tags from a slug list. Optionally write history and bump
        latest_version when the slug set changes.
        """
        if self.pk is None:
            raise ValueError("Cannot set tags before the fitting is saved")
        coerced = self.coerce_tags(raw)
        current = self.tag_slugs()
        if coerced == current:
            return coerced

        if write_history and self.latest_version:
            old = (
                EveFitting.all_objects.filter(pk=self.pk)
                .values(
                    *EVE_FITTING_VERSIONED_SCALAR_FIELDS,
                    "latest_version",
                    "name",
                    "ship_id",
                )
                .first()
            )
            if old and old["latest_version"]:
                EveFittingHistory.objects.create(
                    fitting_id=self.pk,
                    superseded_version_id=old["latest_version"],
                    name=old["name"],
                    ship_id=old["ship_id"],
                    eft_format=old["eft_format"],
                    description=old["description"],
                    aliases=old["aliases"],
                    minimum_pod=old["minimum_pod"],
                    recommended_pod=old["recommended_pod"],
                    tags=current,
                )
                new_version = str(uuid.uuid4())
                EveFitting.all_objects.filter(pk=self.pk).update(
                    latest_version=new_version
                )
                self.latest_version = new_version

        self.tags.set(
            [
                EveFittingTag.objects.get_or_create(
                    slug=slug,
                    defaults={
                        "label": dict(FittingTag.choices).get(slug, slug)
                    },
                )[0]
                for slug in coerced
            ]
        )
        return coerced

    def clean(self):
        super().clean()
        if self.known_key == "":
            self.known_key = None
        if self.known_key is not None:
            allowed = {c.value for c in KnownFitting}
            if self.known_key not in allowed:
                raise ValidationError(
                    {
                        "known_key": f"invalid known fitting key: {self.known_key!r}"
                    }
                )
            if EveFitting.known_key_in_use(self.known_key, exclude_pk=self.pk):
                raise ValidationError(
                    {
                        "known_key": (
                            f"known key {self.known_key!r} is already assigned "
                            f"to another fitting."
                        )
                    }
                )

    # Atomic, so the change and its history are saved together or not at all.
    @transaction.atomic
    def save(self, *args, **kwargs):
        if self.known_key == "":
            self.known_key = None
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "known_key"}

        derived_name = self.fitting_name_from_eft(self.eft_format)
        if derived_name and derived_name != self.name:
            self.name = derived_name
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "name"}

        if self.pk is None:
            if not self.latest_version:
                self.latest_version = str(uuid.uuid4())
        else:
            old = (
                EveFitting.all_objects.filter(pk=self.pk)
                .values(
                    *EVE_FITTING_VERSIONED_SCALAR_FIELDS,
                    "latest_version",
                    "name",
                    "ship_id",
                )
                .first()
            )
            if old:
                versioned_changed = any(
                    not _eve_fitting_versioned_field_equal(
                        f, old.get(f), getattr(self, f)
                    )
                    for f in EVE_FITTING_VERSIONED_SCALAR_FIELDS
                )
                if versioned_changed:
                    if old["latest_version"]:
                        EveFittingHistory.objects.create(
                            fitting_id=self.pk,
                            superseded_version_id=old["latest_version"],
                            name=old["name"],
                            ship_id=old["ship_id"],
                            eft_format=old["eft_format"],
                            description=old["description"],
                            aliases=old["aliases"],
                            minimum_pod=old["minimum_pod"],
                            recommended_pod=old["recommended_pod"],
                            tags=self.tag_slugs(),
                        )
                    self.latest_version = str(uuid.uuid4())

        super().save(*args, **kwargs)

    def skill_override_snapshot(self) -> list[dict]:
        """Overrides as stored in EveFittingHistory.skill_overrides."""
        if self.pk is None:
            return []
        return [
            {
                "skill_id": o.skill_id,
                "action": o.action,
                "tier": o.tier,
                "level": o.level,
                "note": o.note,
            }
            for o in self.skill_overrides.order_by("skill_id", "tier")
        ]

    def record_requirement_change(
        self, old_capability: str, old_overrides: list
    ):
        """Version a capability or skill-override edit like a tag edit.

        Writes the previous state to EveFittingHistory and bumps
        latest_version, so the capability engine recomputes this fitting.
        """
        if not self.latest_version:
            return
        EveFittingHistory.objects.create(
            fitting_id=self.pk,
            superseded_version_id=self.latest_version,
            name=self.name,
            ship_id=self.ship_id,
            eft_format=self.eft_format,
            description=self.description,
            aliases=self.aliases,
            minimum_pod=self.minimum_pod,
            recommended_pod=self.recommended_pod,
            tags=self.tag_slugs(),
            capability=old_capability or "",
            skill_overrides=old_overrides,
        )
        self.latest_version = str(uuid.uuid4())
        EveFitting.all_objects.filter(pk=self.pk).update(
            latest_version=self.latest_version
        )

    @staticmethod
    def ship_name_from_eft(eft_format):
        """Ship name from the EFT header ``[ShipName, Fitting name]``."""
        return parse_eft_header(eft_format)[0]

    @staticmethod
    def fitting_name_from_eft(eft_format):
        """Fitting name from the EFT header ``[ShipName, Fitting name]``."""
        return parse_eft_header(eft_format)[1]


class EveFittingPod(RecordedSaveMixin, MinmatarSoftDeleteModel):
    """Named implant loadout linked to ship fittings."""

    name = models.CharField(max_length=255)
    priority = models.PositiveSmallIntegerField(
        default=100,
        help_text="Lower numbers are higher precedence when multiple pods apply.",
    )
    description = models.TextField(blank=True, default="")
    pod_format = models.TextField(
        blank=True,
        default="",
        help_text="Newline-separated implant names.",
    )
    escape_frigate_fittings = models.ManyToManyField(
        EveFitting,
        blank=True,
        related_name="escape_pod_configs",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["priority", "name"]

    def __str__(self):
        return str(self.name)

    def clean(self):
        super().clean()
        if self.pk is None:
            return
        invalid = [
            fitting.name
            for fitting in self.escape_frigate_fittings.all()
            if FittingTag.ESCAPE_FRIGATE not in fitting.tag_slugs()
        ]
        if invalid:
            raise ValidationError(
                "Escape frigate fittings must have the escape_frigate tag: "
                + ", ".join(invalid)
            )


class EveFittingHistory(models.Model):
    """
    Snapshot of an EveFitting before a versioned change. superseded_version_id is the
    latest_version UUID that was replaced.
    """

    fitting = models.ForeignKey(
        EveFitting,
        on_delete=models.CASCADE,
        related_name="version_history",
    )
    superseded_version_id = models.CharField(max_length=255, blank=True)
    name = models.CharField(max_length=255)
    ship_id = models.IntegerField()
    eft_format = models.TextField()
    description = models.TextField()
    aliases = models.TextField(blank=True, null=True)
    minimum_pod = models.TextField(blank=True)
    recommended_pod = models.TextField(blank=True)
    tags = models.JSONField(default=list, blank=True)
    capability = models.CharField(max_length=32, blank=True, default="")
    skill_overrides = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        vid = str(self.superseded_version_id or "—")
        return f"{self.fitting.name} ({vid[:8]})"


class EveFittingRefit(RecordedSaveMixin, models.Model):
    """
    A refit of an EveFitting: the same ship with the same slot layout (same contents)
    but different modules fitted. The refit's EFT must describe the same ship as the
    base fitting.
    """

    base_fitting = models.ForeignKey(
        EveFitting, on_delete=models.CASCADE, related_name="refits"
    )
    name = models.CharField(max_length=255)
    eft_format = models.TextField()
    description = models.TextField(blank=True)
    needs_review = models.BooleanField(
        default=False,
        help_text=(
            "Set when the base fitting EFT changes; clear after reviewing "
            "this refit."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [["base_fitting", "name"]]
        ordering = ["base_fitting", "name"]

    def __str__(self):
        return f"{self.base_fitting.name} — {self.name}"

    def save(self, *args, **kwargs):
        derived_name = EveFitting.fitting_name_from_eft(self.eft_format)
        if derived_name and derived_name != self.name:
            self.name = derived_name
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "name"}

        base_ship = EveFitting.ship_name_from_eft(self.base_fitting.eft_format)
        refit_ship = EveFitting.ship_name_from_eft(self.eft_format)
        if base_ship != refit_ship:
            raise ValidationError(
                f"Refit ship '{refit_ship}' must match base fitting ship '{base_ship}'"
            )
        super().save(*args, **kwargs)


class EveFittingModuleSubstitution(RecordedSaveMixin, models.Model):
    """
    Per-fitting seeder fallback: if the preferred module cannot be sourced,
    buy/stock one of these substitutes instead.

    A fitting may list several substitutes for the same preferred module.
    """

    fitting = models.ForeignKey(
        EveFitting,
        on_delete=models.CASCADE,
        related_name="module_substitutions",
    )
    preferred_module = models.ForeignKey(
        EveType,
        on_delete=models.CASCADE,
        related_name="+",
        verbose_name="If unavailable",
    )
    substitute_module = models.ForeignKey(
        EveType,
        on_delete=models.CASCADE,
        related_name="+",
        verbose_name="Buy instead",
    )
    notes = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Optional context for seeders (e.g. why this swap is acceptable).",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["fitting", "preferred_module", "substitute_module"],
                name="unique_fitting_preferred_substitute_module",
            ),
        ]
        ordering = ["preferred_module__name", "substitute_module__name"]
        verbose_name = "module substitution"
        verbose_name_plural = "module substitutions"

    def __str__(self):
        preferred = (
            self.preferred_module.name if self.preferred_module_id else "?"
        )
        substitute = (
            self.substitute_module.name if self.substitute_module_id else "?"
        )
        return f"{preferred} → {substitute}"

    def clean(self):
        super().clean()
        if (
            self.preferred_module_id
            and self.substitute_module_id
            and self.preferred_module_id == self.substitute_module_id
        ):
            raise ValidationError(
                {
                    "substitute_module": (
                        "Substitute must be a different module than the preferred one."
                    )
                }
            )


class EveFittingSkillOverride(RecordedSaveMixin, models.Model):
    """
    A doctrine-team correction to the computed skill requirements of a
    fitting. Most fittings never need one: the capability engine computes
    every requirement. Edited on the fitting's admin page.
    """

    ACTION_SET_LEVEL = "set_level"
    ACTION_EXCLUDE = "exclude"
    ACTION_CHOICES = [
        (ACTION_SET_LEVEL, "Require this level"),
        (ACTION_EXCLUDE, "Remove this skill"),
    ]
    TIER_CHOICES = [
        ("required", "Required (to fly it)"),
        ("core", "Core (doctrine-ready)"),
        ("optimal", "Optimal (worth training)"),
    ]

    fitting = models.ForeignKey(
        EveFitting,
        on_delete=models.CASCADE,
        related_name="skill_overrides",
    )
    skill = models.ForeignKey(
        EveType,
        on_delete=models.CASCADE,
        related_name="+",
        limit_choices_to={"eve_group__eve_category_id": 16},
    )
    action = models.CharField(
        max_length=16, choices=ACTION_CHOICES, default=ACTION_SET_LEVEL
    )
    tier = models.CharField(
        max_length=16, choices=TIER_CHOICES, default="core"
    )
    level = models.PositiveSmallIntegerField(default=0)
    note = models.CharField(max_length=255, blank=True, default="")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["fitting", "skill", "tier"],
                name="unique_fitting_skill_override",
            )
        ]

    def clean(self):
        super().clean()
        if self.action == self.ACTION_SET_LEVEL and not 1 <= self.level <= 5:
            raise ValidationError({"level": "Pick a level from 1 to 5."})

    def __str__(self):
        return f"{self.fitting} – {self.skill} {self.action} {self.tier} {self.level}"


class EveDoctrine(MinmatarSoftDeleteModel):  # pragma: allowlist secret
    """
    Model for storing doctrines.

    Removing a doctrine soft-deletes it. It drops out of every list and
    picker, and a fleet that already uses it can still load it.
    """

    type_choices = (
        (DOCTRINE_TYPE_EXPERIMENTAL, "Experimental"),
        (DOCTRINE_TYPE_NON_STRATEGIC, "Non strategic"),
        (DOCTRINE_TYPE_STRATEGIC, "Strategic"),
        (DOCTRINE_TYPE_CAPITAL, "Capital ships"),
    )
    # Uniqueness is among live rows only, so a removed doctrine's name can
    # be used again.
    name = models.CharField(max_length=255)
    type = models.CharField(max_length=255, choices=type_choices)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    description = models.TextField()
    locations = models.ManyToManyField(EveLocation, blank=True)
    # Off: one line-up, and nothing says Navy or Open. docs/fittings.md.
    navy_variant = models.BooleanField(default=False, db_default=False)
    # The variant a fleet starts on, by location: ``{"1022167642188": "navy"}``.
    # A location left out starts on Open.
    default_variants = models.JSONField(
        default=dict, blank=True, db_default={}
    )
    latest_version = models.CharField(max_length=255, blank=True)

    @property
    def retired(self) -> bool:
        """True when this doctrine has been soft-deleted."""
        return self.deleted is not None

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["name"],
                condition=models.Q(deleted__isnull=True),
                name="unique_evedoctrine_name_not_deleted",
            ),
        ]
        permissions = [
            (
                "change_doctrine_non_strategic",
                "Can propose non strategic doctrine changes",
            ),
            (
                "approve_doctrine_non_strategic",
                "Can approve non strategic doctrine changes",
            ),
            (
                "change_doctrine_strategic",
                "Can propose strategic doctrine changes",
            ),
            (
                "approve_doctrine_strategic",
                "Can approve strategic doctrine changes",
            ),
            (
                "change_doctrine_fitting_non_strategic",
                "Can propose non strategic doctrine fitting changes",
            ),
            (
                "approve_doctrine_fitting_non_strategic",
                "Can approve non strategic doctrine fitting changes",
            ),
            (
                "change_doctrine_fitting_strategic",
                "Can propose strategic doctrine fitting changes",
            ),
            (
                "approve_doctrine_fitting_strategic",
                "Can approve doctrine fittings (strategic)",
            ),
        ]

    @property
    def doctrine_link(self):
        return doctrine_url(self.id)

    def __str__(self):
        return str(self.name)

    @transaction.atomic
    def save_without_versioning(self, *args, **kwargs):
        """Save without bumping latest_version / history (approval apply)."""
        self._skip_doctrine_versioning = True
        try:
            return super().save(*args, **kwargs)
        finally:
            if hasattr(self, "_skip_doctrine_versioning"):
                del self._skip_doctrine_versioning

    @transaction.atomic
    def save(self, *args, **kwargs):
        if getattr(self, "_skip_doctrine_versioning", False):
            super().save(*args, **kwargs)
            return

        if self.pk is None:
            if not self.latest_version:
                self.latest_version = str(uuid.uuid4())
        else:
            old = (
                EveDoctrine.all_objects.filter(pk=self.pk)
                .values(*EVE_DOCTRINE_VERSIONED_FIELDS, "latest_version")
                .first()
            )
            if old:
                scalar_changed = any(
                    not _eve_doctrine_scalar_equal(
                        f, old.get(f), getattr(self, f)
                    )
                    for f in EVE_DOCTRINE_VERSIONED_FIELDS
                )
                if scalar_changed and old["latest_version"]:
                    prior = EveDoctrine.all_objects.get(pk=self.pk)
                    EveDoctrineHistory.objects.create(
                        doctrine_id=self.pk,
                        superseded_version_id=old["latest_version"],
                        name=old["name"],
                        type=old["type"],
                        description=old["description"],
                        composition=composition_snapshot_for_doctrine(prior),
                        location_ids=location_ids_for_doctrine(prior),
                    )
                    self.latest_version = str(uuid.uuid4())

        super().save(*args, **kwargs)


class EveDoctrineHistory(models.Model):
    doctrine = models.ForeignKey(
        EveDoctrine,
        on_delete=models.CASCADE,
        related_name="version_history",
    )
    superseded_version_id = models.CharField(max_length=255, blank=True)
    name = models.CharField(max_length=255)
    type = models.CharField(max_length=255)
    description = models.TextField()
    composition = models.JSONField(default=dict)
    location_ids = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        vid = str(self.superseded_version_id or "—")
        return f"{self.doctrine.name} ({vid[:8]})"


class EveDoctrineFitting(RecordedSaveMixin, models.Model):
    """
    Model for storing fittings in a doctrine
    """

    role_choices = tuple(DOCTRINE_FITTING_ROLE_LABELS.items())

    doctrine = models.ForeignKey(EveDoctrine, on_delete=models.CASCADE)
    fitting = models.ForeignKey(EveFitting, on_delete=models.CASCADE)
    role = models.CharField(max_length=255, choices=role_choices)
    # What the fit does here (the Fleet Roles guide), when a reviewer set it.
    # Blank: worked out from its modules (fittings.helpers.fleet_roles).
    fleet_role = models.CharField(
        max_length=32,
        choices=FleetRole.choices,
        blank=True,
        default="",
        db_default="",
    )
    # Which capital of its class to bring first. Blank: no order.
    capital_order = models.CharField(
        max_length=16,
        choices=CapitalOrder.choices,
        blank=True,
        default="",
        db_default="",
    )
    # The one variant it is in. Blank: both, or a doctrine without a Navy
    # variant. docs/fittings.md, "Navy and Open".
    variant = models.CharField(
        max_length=16,
        choices=DoctrineVariant.choices,
        blank=True,
        default="",
        db_default="",
    )

    def __str__(self):
        return f"{self.doctrine.name} - {self.fitting.name}"


class ChangeRequestStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    CANCELLED = "cancelled", "Cancelled"


class ChangeRequestSource(models.TextChoices):
    """Where a change request came from. A request an AI assistant
    submitted is only ever reviewed by a person on the site."""

    SITE = "site", "Site"
    ASSISTANT = "assistant", "AI assistant"


class EveDoctrineChangeRequest(models.Model):
    doctrine = models.ForeignKey(
        EveDoctrine,
        on_delete=models.CASCADE,
        related_name="change_requests",
    )
    status = models.CharField(
        max_length=32,
        choices=ChangeRequestStatus.choices,
        default=ChangeRequestStatus.PENDING,
    )
    tier = models.CharField(max_length=32)
    change_kind = models.CharField(max_length=64, default="full")
    payload = models.JSONField()
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="submitted_doctrine_change_requests",
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_doctrine_change_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    # Why the submitter proposed the change, shown to reviewers.
    submit_note = models.TextField(blank=True, default="")
    submitted_via = models.CharField(
        max_length=16,
        choices=ChangeRequestSource.choices,
        default=ChangeRequestSource.SITE,
        db_default=ChangeRequestSource.SITE,
    )

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.doctrine.name} ({self.status})"


class EveFittingChangeRequest(models.Model):
    fitting = models.ForeignKey(
        EveFitting,
        on_delete=models.CASCADE,
        related_name="change_requests",
    )
    refit = models.ForeignKey(
        EveFittingRefit,
        # SET_NULL: approving refit_delete removes the refit; keep the
        # request row for audit and avoid save() failing on a cleared pk.
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="change_requests",
    )
    status = models.CharField(
        max_length=32,
        choices=ChangeRequestStatus.choices,
        default=ChangeRequestStatus.PENDING,
    )
    tier = models.CharField(max_length=32)
    change_kind = models.CharField(max_length=64)
    payload = models.JSONField()
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="submitted_fitting_change_requests",
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_fitting_change_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    # Why the submitter proposed the change, shown to reviewers.
    submit_note = models.TextField(blank=True, default="")
    submitted_via = models.CharField(
        max_length=16,
        choices=ChangeRequestSource.choices,
        default=ChangeRequestSource.SITE,
        db_default=ChangeRequestSource.SITE,
    )

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.fitting.name} ({self.status})"


class RevisionKind(models.TextChoices):
    FITTING = "fitting", "Fitting"
    DOCTRINE = "doctrine", "Doctrine"


class RevisionSource(models.TextChoices):
    """How a change was made."""

    REQUEST = "request", "Approved change request"
    DIRECT = "direct", "Edited directly on the site"
    ADMIN = "admin", "Django admin"
    SYSTEM = "system", "Site code or a command"
    OUTSIDE = "outside", "Changed outside the site's code"
    BASELINE = "baseline", "State when this history began"
    LEGACY = "legacy", "Imported from the older history"


class AppendOnlyError(TypeError):
    """Change history is only ever added to."""


class ChangeRevisionQuerySet(models.QuerySet):
    def _refuse(self, *args, **kwargs):
        raise AppendOnlyError("Change history can't be edited or deleted")

    update = _refuse
    delete = _refuse
    bulk_update = _refuse
    bulk_create = _refuse
    update_or_create = _refuse


class ChangeRevision(models.Model):
    """One state of a fitting or doctrine, written once and never changed.

    ``snapshot`` is everything about it after the change (docs/fittings.md,
    "Change history"). The row holds plain ids and names, no foreign keys, so
    it outlives the fitting, the request and the people it names. ``hash``
    covers the row and the hash before it: an edited or removed row breaks
    the object's chain, and the hourly check reports it. ``ChangeHead`` holds
    the end of each chain, so removing its newest rows shows too.
    """

    kind = models.CharField(max_length=16, choices=RevisionKind.choices)
    object_id = models.PositiveBigIntegerField()
    number = models.PositiveIntegerField()
    name = models.CharField(max_length=255)
    snapshot = models.JSONField()
    # Snapshot fields that differ from the revision before.
    changes = models.JSONField(default=list)
    source = models.CharField(max_length=16, choices=RevisionSource.choices)
    actor_id = models.PositiveBigIntegerField(null=True)
    actor_name = models.CharField(max_length=255, blank=True)
    # The change request this came from, and who proposed it.
    change_request_id = models.PositiveBigIntegerField(null=True)
    proposed_by_name = models.CharField(max_length=255, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField()
    previous_hash = models.CharField(max_length=64, blank=True)
    hash = models.CharField(max_length=64)

    objects = ChangeRevisionQuerySet.as_manager()

    class Meta:
        ordering = ["kind", "object_id", "-number"]
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "object_id", "number"],
                name="unique_change_revision_number",
            )
        ]

    def __str__(self):
        return f"{self.kind} {self.name} #{self.number}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise AppendOnlyError("Change history can't be edited")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Change history can't be deleted")


class ChangeHead(models.Model):
    """The newest revision of a fitting or doctrine, kept apart from the
    revisions: a history that ends before its head had rows removed."""

    kind = models.CharField(max_length=16, choices=RevisionKind.choices)
    object_id = models.PositiveBigIntegerField()
    number = models.PositiveIntegerField()
    hash = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "object_id"], name="unique_change_head"
            )
        ]

    def __str__(self):
        return f"{self.kind} {self.object_id} #{self.number}"


class DeployedShip(models.Model):
    """An assembled doctrine ship in a pilot's hangar at a deployment, and
    what is inside it.

    From the character's ESI assets, for hulls of the doctrines flown from
    there only. Rewritten whenever the assets are read
    (``fittings.helpers.deployed_ships``). Only its pilot is told about it.
    """

    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="deployed_ships",
        # The unique constraint's index leads with it.
        db_index=False,
    )
    item_id = models.BigIntegerField()
    ship_id = models.IntegerField()
    location_id = models.BigIntegerField()
    # {type id: units} of everything aboard: fitted, loaded, in its holds
    # and drone bay. JSON keys, so the ids are strings.
    contents = models.JSONField(default=dict)
    # {"low": 7, "mid": 4, ...}: slots with a module in them. Null until the
    # assets are read again after this was added.
    slots = models.JSONField(null=True, default=None)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "item_id"],
                name="fittings_deployed_ship_unique",
            )
        ]

    def __str__(self) -> str:
        return f"{self.ship_id} ({self.item_id}) at {self.location_id}"
