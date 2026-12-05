from __future__ import annotations

from django.db import models
from django.utils import timezone


class FeedMonitoredSystem(models.Model):
    class Source(models.TextChoices):
        FW_WARZONE = "fw_warzone", "FW warzone (seeded)"
        MANUAL = "manual", "Manual admin addition"
        CAMPAIGN = "campaign", "Campaign theater"

    solar_system_id = models.BigIntegerField(unique=True, db_index=True)
    name = models.CharField(max_length=128)
    source = models.CharField(
        max_length=16, choices=Source.choices, default=Source.FW_WARZONE
    )
    is_active = models.BooleanField(default=True)
    # db_default keeps inserts from code that predates these columns working.
    is_home = models.BooleanField(
        default=True,
        db_default=True,
        help_text=(
            "Home theater: the alliance's own feed, pings and intel. Off for "
            "systems watched only because a campaign deploys there."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.solar_system_id})"


class FeedDeploymentSystem(models.Model):
    """A system in a campaign's deployment theater.

    Rebuilt from the campaign (systems, structures, constellation and region
    areas) by ``campaigns.services.deployments``. A system can be Home and in
    any number of deployments; each one gets its own capital and Amarr fleet
    alerts in that campaign's coordination intel channel.
    """

    # campaigns.Campaign id. Not a foreign key: campaigns already depends on
    # feed, and the rebuild removes rows for campaigns that are gone.
    campaign_id = models.BigIntegerField(db_index=True)
    solar_system_id = models.BigIntegerField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["campaign_id", "solar_system_id"],
                name="feed_deployment_system_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"Campaign {self.campaign_id}: system {self.solar_system_id}"


class FeedSystemContestedSnapshot(models.Model):
    """Hourly contested % reading for a monitored FW system."""

    solar_system_id = models.BigIntegerField(db_index=True)
    contested_percent = models.FloatField()
    occupier_faction_id = models.IntegerField(null=True, blank=True)
    victor_faction_id = models.IntegerField(null=True, blank=True)
    captured_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["solar_system_id", "-captured_at"]),
        ]
        ordering = ["-captured_at"]

    def __str__(self) -> str:
        return (
            f"System {self.solar_system_id} @ {self.contested_percent:.1f}% "
            f"({self.captured_at.isoformat()})"
        )


class FeedR2z2Cursor(models.Model):
    """Singleton cursor for R2Z2 poller (live + catch-up)."""

    # Kept in sync with live_sequence_id for backward compatibility.
    last_sequence_id = models.BigIntegerField(default=0)
    live_sequence_id = models.BigIntegerField(default=0)
    catchup_sequence_id = models.BigIntegerField(default=0)
    paused_until = models.DateTimeField(null=True, blank=True)
    live_idle_until = models.DateTimeField(null=True, blank=True)
    last_request_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "R2Z2 cursor"

    @classmethod
    def get_singleton(cls) -> FeedR2z2Cursor:
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


VICTIM_AFFILIATION_FIELDS = (
    "victim_corporation_id",
    "victim_alliance_id",
    "victim_faction_id",
)


class FeedKillmail(models.Model):
    killmail_id = models.BigIntegerField(unique=True, db_index=True)
    hash = models.CharField(max_length=64)
    killmail_time = models.DateTimeField(db_index=True)
    solar_system_id = models.BigIntegerField(db_index=True)
    victim_character_id = models.BigIntegerField(null=True, blank=True)
    victim_ship_type_id = models.BigIntegerField(null=True, blank=True)
    # Copied from raw_killmail on save, so readers that scan many mails (the
    # landing page reads a week of the feed every two minutes) don't extract
    # them from the JSON on every row.
    victim_corporation_id = models.BigIntegerField(null=True, blank=True)
    victim_alliance_id = models.BigIntegerField(null=True, blank=True)
    victim_faction_id = models.BigIntegerField(null=True, blank=True)
    attacker_summary = models.JSONField(default=list)
    raw_killmail = models.JSONField()
    zkb_meta = models.JSONField(default=dict)
    zkill_sequence_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["solar_system_id", "killmail_time"]),
            # Intel sightings read each pass's new mails by created_at.
            models.Index(fields=["created_at"]),
        ]
        ordering = ["-killmail_time"]

    def __str__(self) -> str:
        return f"Killmail {self.killmail_id}"

    def save(self, *args, **kwargs):
        victim = (self.raw_killmail or {}).get("victim") or {}
        self.victim_corporation_id = victim.get("corporation_id")
        self.victim_alliance_id = victim.get("alliance_id")
        self.victim_faction_id = victim.get("faction_id")
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "raw_killmail" in update_fields:
            kwargs["update_fields"] = {
                *update_fields,
                *VICTIM_AFFILIATION_FIELDS,
            }
        super().save(*args, **kwargs)


class FeedCharacterAffiliation(models.Model):
    """Cached militia enlistment for characters seen in the feed."""

    character_id = models.BigIntegerField(unique=True, db_index=True)
    faction_id = models.IntegerField(null=True, blank=True, db_index=True)
    corporation_id = models.BigIntegerField(null=True, blank=True)
    alliance_id = models.BigIntegerField(null=True, blank=True)
    esi_checked_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="When ESI affiliations last confirmed this row.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["created_at"]),
            models.Index(fields=["esi_checked_at"]),
        ]
        ordering = ["character_id"]

    @property
    def esi_checked(self) -> bool:
        return self.esi_checked_at is not None

    def __str__(self) -> str:
        return f"Char {self.character_id} -> {self.faction_id}"


class FeedCluster(models.Model):
    class ClusterType(models.TextChoices):
        KILL_BURST = "kill_burst", "Kill burst"
        FLEET_ENGAGEMENT = "fleet_engagement", "Fleet engagement"

    cluster_type = models.CharField(max_length=32, choices=ClusterType.choices)
    cluster_key = models.CharField(max_length=256, unique=True)
    solar_system_id = models.BigIntegerField(db_index=True)
    dominant_faction_id = models.IntegerField(null=True, blank=True)
    started_at = models.DateTimeField()
    last_kill_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    kill_count = models.PositiveIntegerField(default=0)
    pilot_count = models.PositiveIntegerField(default=0)
    ship_counts = models.JSONField(default=dict)
    attacker_ids = models.JSONField(default=list)
    killmail_ids = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["cluster_type", "is_active"]),
            models.Index(fields=["solar_system_id", "started_at"]),
        ]
        ordering = ["-last_kill_at"]

    def __str__(self) -> str:
        return str(self.cluster_key)


class FeedRollupConfig(models.Model):
    rollup_code = models.CharField(max_length=64, unique=True)
    is_enabled = models.BooleanField(default=True)
    config = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Feed rollup config"

    def __str__(self) -> str:
        return str(self.rollup_code)


class FeedEvent(models.Model):
    class Kind(models.TextChoices):
        FLEET_ACTIVE = "fleet_active", "Fleet active"
        KILLMAIL_BATCH = "killmail_batch", "Killmail batch"
        CONTESTED_CHANGE = "contested_change", "Contested change"
        FLEET_KILLS = "fleet_kills", "Fleet kills"

    class Accent(models.TextChoices):
        COMBAT = "combat", "Combat"
        MILITIA = "militia", "Militia"
        AMARR = "amarr", "Amarr"

    kind = models.CharField(max_length=32, choices=Kind.choices)
    occurred_at = models.DateTimeField(db_index=True)
    title = models.CharField(max_length=256)
    subheader = models.CharField(max_length=512, blank=True, default="")
    preview = models.TextField(blank=True, default="")
    body = models.TextField(blank=True, default="")
    payload = models.JSONField(default=dict)
    accent = models.CharField(
        max_length=16, choices=Accent.choices, default=Accent.COMBAT
    )
    rollup_code = models.CharField(max_length=64, db_index=True)
    rollup_version = models.PositiveIntegerField(default=1)
    cluster_key = models.CharField(
        max_length=256, blank=True, default="", db_index=True
    )
    source_type = models.CharField(max_length=64, blank=True, default="")
    source_id = models.BigIntegerField(null=True, blank=True)
    computed_at = models.DateTimeField(default=timezone.now)
    is_active = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["-occurred_at", "-id"]),
            models.Index(fields=["rollup_code", "cluster_key"]),
            models.Index(fields=["source_type", "source_id"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["rollup_code", "cluster_key"],
                condition=models.Q(cluster_key__gt=""),
                name="feed_event_rollup_cluster_unique",
            ),
            models.UniqueConstraint(
                fields=["source_type", "source_id"],
                condition=models.Q(source_type__gt=""),
                name="feed_event_source_unique",
            ),
        ]
        ordering = ["-occurred_at", "-id"]

    def __str__(self) -> str:
        return f"{self.kind}: {self.title}"


class FeedEventKillmailLink(models.Model):
    feed_event = models.ForeignKey(
        FeedEvent, on_delete=models.CASCADE, related_name="killmail_links"
    )
    feed_killmail = models.ForeignKey(
        FeedKillmail, on_delete=models.CASCADE, related_name="event_links"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["feed_event", "feed_killmail"],
                name="feed_event_killmail_unique",
            ),
        ]


class FeedEventFleetLink(models.Model):
    feed_event = models.ForeignKey(
        FeedEvent, on_delete=models.CASCADE, related_name="fleet_links"
    )
    fleet_instance_id = models.BigIntegerField(db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["feed_event", "fleet_instance_id"],
                name="feed_event_fleet_unique",
            ),
        ]


HOME_SCOPE = "home"


class FeedCapitalAlert(models.Model):
    """One Discord message for a capital presence near Amamake (Home) or
    near a deployment's staging system (``campaign_id`` set).

    Further capital-related kills in the same system, or the same capital
    pilot(s) crossing systems (within the session TTL), edit this message
    instead of posting new ones. ``systems`` holds the ordered chain.
    """

    solar_system_id = models.BigIntegerField(db_index=True)
    system_name = models.CharField(max_length=64)
    distance_ly = models.FloatField()
    # [{solar_system_id, system_name, distance_ly}, ...] ordered sighting chain
    systems = models.JSONField(default=list)
    # [{type_id, name, role, count, characters}, ...]
    capitals = models.JSONField(default=list)
    # [{killmail_id, ship_name, time_hhmm}, ...]
    kills = models.JSONField(default=list)
    # {attacker_count, main_group, top_ship, group_counts, ship_counts}
    composition = models.JSONField(default=dict)
    # [{channel_id, message_id}, ...]
    discord_messages = models.JSONField(default=list)
    # Deployment alert for this campaign; null for the Home alert.
    campaign_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    last_activity_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-last_activity_at"]

    def __str__(self) -> str:
        return f"Capital alert {self.system_name} ({self.solar_system_id})"


class FeedCapitalPing(models.Model):
    """Per-killmail, per-theater dedup / audit for capital alerts."""

    killmail_id = models.BigIntegerField(db_index=True)
    # "home" or "campaign:<id>": one kill can alert Home and a deployment.
    scope = models.CharField(
        max_length=32, default=HOME_SCOPE, db_default=HOME_SCOPE
    )
    alert = models.ForeignKey(
        FeedCapitalAlert,
        on_delete=models.CASCADE,
        related_name="pings",
        null=True,
        blank=True,
    )
    solar_system_id = models.BigIntegerField()
    distance_ly = models.FloatField()
    discord_message_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["killmail_id", "scope"],
                name="feed_capital_ping_scope_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"Capital ping {self.killmail_id} ({self.scope})"


class FeedAmarrFleetAlert(models.Model):
    """One Discord message for an Amarr fleet engagement.

    Further ``fleet_active`` rollup updates for the same system (within the
    session TTL) edit this message instead of posting new ones. ``systems``
    holds the ordered sighting chain when the fight moves.
    """

    solar_system_id = models.BigIntegerField(db_index=True)
    system_name = models.CharField(max_length=64)
    # [{solar_system_id, system_name}, ...] ordered sighting chain
    systems = models.JSONField(default=list)
    title = models.CharField(max_length=256)
    subheader = models.CharField(max_length=512, blank=True, default="")
    preview = models.TextField(blank=True, default="")
    kills = models.PositiveIntegerField(default=0)
    pilots = models.PositiveIntegerField(default=0)
    # [{character_id, name}, ...]
    roster = models.JSONField(default=list)
    roster_total = models.PositiveIntegerField(default=0)
    # {"type_id": count} of the fight's Amarr hulls, from its FeedCluster
    # (the intel window shows the biggest ones).
    ship_counts = models.JSONField(default=dict)
    cluster_key = models.CharField(max_length=256, db_index=True)
    # [{channel_id, message_id}, ...]
    discord_messages = models.JSONField(default=list)
    # Bumped on every Discord edit (at least every few minutes while the
    # rollup is live), so it keeps the session open but isn't when the fight
    # happened. fight_at is the rollup's newest kill.
    # Deployment alert for this campaign; null for the Home alert.
    campaign_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    last_activity_at = models.DateTimeField(db_index=True)
    fight_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-last_activity_at"]

    def __str__(self) -> str:
        return f"Amarr fleet alert {self.system_name} ({self.solar_system_id})"


class FeedAmarrFleetPing(models.Model):
    """Per-cluster_key, per-theater dedup / audit for Amarr fleet alerts."""

    cluster_key = models.CharField(max_length=256, db_index=True)
    # "home" or "campaign:<id>", as on FeedCapitalPing.
    scope = models.CharField(
        max_length=32, default=HOME_SCOPE, db_default=HOME_SCOPE
    )
    alert = models.ForeignKey(
        FeedAmarrFleetAlert,
        on_delete=models.CASCADE,
        related_name="pings",
        null=True,
        blank=True,
    )
    solar_system_id = models.BigIntegerField()
    discord_message_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["cluster_key", "scope"],
                name="feed_amarr_fleet_ping_scope_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"Amarr fleet ping {self.cluster_key} ({self.scope})"
