import logging

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from eveuniverse.models import EveFaction

from eveonline.client import EsiClient
from eveonline.constants import (
    MINMATAR_FACTION_ID,
    MINMATAR_FLEET_ALLIANCE_ID,
    MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID,
)
from eveonline.helpers.esi import parse_esi_date
from eveonline.models.alliances import EveAlliance
from eveonline.models.characters import EveCharacter
from eveonline.models.contracts import EsiContractFields

logger = logging.getLogger(__name__)


class EveCorporation(models.Model):
    """Corporation model"""

    corporation_id = models.IntegerField(unique=True)
    # What the corporation is about in a few words ("Casual PvP"), under its
    # name on the Our corporations slides. db_default: the release still
    # running during a deploy inserts rows without this column.
    tagline = models.CharField(
        max_length=40, blank=True, default="", db_default=""
    )
    # What it does for new pilots in a few words ("Free ships in their
    # hangars"), on the corporation quiz's result.
    new_pilots_line = models.CharField(
        max_length=40, blank=True, default="", db_default=""
    )
    introduction = models.TextField(blank=True)
    biography = models.TextField(blank=True)
    executor_notes = models.TextField(blank=True)
    timezones = models.TextField(blank=True)
    requirements = models.TextField(blank=True)
    name = models.CharField(max_length=255, blank=True)
    ticker = models.CharField(max_length=255, blank=True, null=True)
    member_count = models.IntegerField(blank=True, null=True)
    # From ESI; shown as "Founded" on the About tab.
    date_founded = models.DateTimeField(blank=True, null=True)
    # Whether it takes applications. Its CEO and directors turn it off under
    # Settings > Applications; everything else about the corporation goes on.
    recruitment_active = models.BooleanField(default=True)
    # Raw standing toward the Minmatar Republic (-10..10), read with a
    # director's esi-corporations.read_standings.v1; null until then (#3191).
    minmatar_standing = models.FloatField(null=True, blank=True)
    standings_synced_at = models.DateTimeField(null=True, blank=True)
    trial = models.BooleanField(
        default=False,
        help_text="Whether this corporation is on trial with the alliance.",
    )
    # db_default keeps inserts from code that predates this column working (#3198).
    track_exits = models.BooleanField(
        default=False,
        db_default=False,
        help_text="Track pilots who leave, ask the CEO why, and survey those who left on their own.",
    )

    class ActivityFocus(models.TextChoices):
        """What the Members tab measures (#3266): PvP fleets (the default),
        the mining ledger and buyback contracts, or both. The API schemas
        use this type too, so the choices are written once."""

        PVP = "pvp", "PvP"
        MINING = "mining", "Mining"
        BOTH = "both", "Both"

    activity_focus = models.CharField(
        max_length=8,
        choices=ActivityFocus.choices,
        default=ActivityFocus.PVP,
        db_default=ActivityFocus.PVP,
    )
    generate_corporation_groups = models.BooleanField(
        default=False,
        help_text="When enabled, create and sync Corp <TICKER>, Recruiter, Director, and Gunner groups.",
    )
    ceo = models.ForeignKey(
        EveCharacter, on_delete=models.SET_NULL, blank=True, null=True
    )
    alliance = models.ForeignKey(
        EveAlliance, on_delete=models.SET_NULL, blank=True, null=True
    )
    # Alliance override: while the corporation is in alliance_override_from
    # in game, the site treats it as a member of alliance_override_to (e.g. a
    # BUILD corporation run as FL33T). It wins over ESI for the corporation's
    # alliance and its members' character alliance, so every alliance check,
    # group and Discord role follows it. When the corporation leaves
    # alliance_override_from, the next refresh clears the override.
    # See eveonline.helpers.corporations.alliance_override.
    alliance_override_from = models.ForeignKey(
        EveAlliance,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="+",
        help_text=(
            "The in-game alliance the override applies to (e.g. BUILD). If "
            "the corporation leaves it, the override is removed."
        ),
    )
    alliance_override_to = models.ForeignKey(
        EveAlliance,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="+",
        help_text=(
            "The alliance to treat the corporation as (e.g. FL33T): members "
            "get its groups and Discord roles. Leave both blank to follow "
            "the game."
        ),
    )
    faction = models.ForeignKey(
        EveFaction, on_delete=models.SET_NULL, blank=True, null=True
    )
    directors = models.ManyToManyField(
        EveCharacter, related_name="corporation_director_of", blank=True
    )
    recruiters = models.ManyToManyField(
        EveCharacter, related_name="corporation_recruiter_of", blank=True
    )
    stewards = models.ManyToManyField(
        EveCharacter, related_name="corporation_steward_of", blank=True
    )
    discord_guild = models.ForeignKey(
        "discord.DiscordGuild",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="corporations",
    )
    discord_invite_url = models.URLField(blank=True)
    # What Discord says about the invite, from the last save or daily check
    # (eveonline.helpers.corporations.discord_invite). db_default keeps
    # inserts from code that predates these columns working.
    DISCORD_INVITE_OK = "ok"
    DISCORD_INVITE_DEAD = "dead"
    discord_invite_status = models.CharField(
        max_length=8,
        blank=True,
        db_default="",
        choices=(
            (DISCORD_INVITE_OK, "Working"),
            (DISCORD_INVITE_DEAD, "Expired or deleted"),
        ),
        help_text="Blank until Discord has been asked about the invite.",
    )
    discord_invite_guild_id = models.BigIntegerField(blank=True, null=True)
    discord_invite_guild_name = models.CharField(
        max_length=100, blank=True, db_default=""
    )
    discord_invite_icon = models.CharField(
        max_length=64, blank=True, db_default=""
    )
    discord_invite_checked_at = models.DateTimeField(blank=True, null=True)
    # The bot path (eveonline.helpers.corporations.discord_bot): the CEO or a
    # director adds our bot to discord_guild, and it keeps a 7-day invite
    # fresh. Visitors get that invite before the pasted discord_invite_url.
    # A blank status means the guild (if any) was linked by hand in the
    # admin, and the bot makes no invites for it.
    DISCORD_BOT_PENDING = "pending"
    DISCORD_BOT_OK = "ok"
    DISCORD_BOT_NO_PERMISSION = "no_permission"
    DISCORD_BOT_REMOVED = "removed"
    discord_bot_status = models.CharField(
        max_length=16,
        blank=True,
        db_default="",
        choices=(
            (DISCORD_BOT_PENDING, "Setting up"),
            (DISCORD_BOT_OK, "Making invites"),
            (DISCORD_BOT_NO_PERMISSION, "Can't create invites"),
            (DISCORD_BOT_REMOVED, "Removed from the server"),
        ),
    )
    discord_bot_guild_icon = models.CharField(
        max_length=64, blank=True, db_default=""
    )
    discord_bot_channel_id = models.BigIntegerField(blank=True, null=True)
    discord_bot_channel_name = models.CharField(
        max_length=100, blank=True, db_default=""
    )
    discord_bot_invite_code = models.CharField(
        max_length=32, blank=True, db_default=""
    )
    discord_bot_invite_expires_at = models.DateTimeField(blank=True, null=True)
    discord_bot_checked_at = models.DateTimeField(blank=True, null=True)
    discord_bot_linked_at = models.DateTimeField(blank=True, null=True)
    discord_bot_linked_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    highlights = models.TextField(blank=True)
    activity_summary = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)
    # Last successful read of the public corporation from ESI (populate);
    # updated_at changes on every save, settings edits included.
    esi_refreshed_at = models.DateTimeField(blank=True, null=True)

    @property
    def type(self):
        alliance_id = self.alliance.alliance_id if self.alliance else None
        if alliance_id == MINMATAR_FLEET_ALLIANCE_ID:
            return "alliance"
        if alliance_id == MINMATAR_FLEET_ASSOCIATES_ALLIANCE_ID:
            return "associate"
        if self.faction and self.faction.id == MINMATAR_FACTION_ID:
            return "militia"
        return "public"

    def has_alliance_override(self) -> bool:
        return bool(
            self.alliance_override_from_id or self.alliance_override_to_id
        )

    def alliance_override_applies(self, in_game_alliance_id) -> bool:
        """Whether the override holds for this in-game alliance id."""
        return bool(
            self.alliance_override_to_id
            and self.alliance_override_from_id
            and in_game_alliance_id
            and self.alliance_override_from.alliance_id == in_game_alliance_id
        )

    def clean(self):
        if bool(self.alliance_override_from_id) != bool(
            self.alliance_override_to_id
        ):
            raise ValidationError(
                "Set both override alliances (from and to), or neither."
            )
        if (
            self.alliance_override_from_id
            and self.alliance_override_from_id == self.alliance_override_to_id
        ):
            raise ValidationError(
                "The override must map to a different alliance."
            )

    @property
    def active(self):
        return self.recruitment_active

    def populate(self):
        logger.info(
            "Fetching external corporation details for %s", self.corporation_id
        )
        response = EsiClient(None).get_corporation(self.corporation_id)
        if not response.success():
            logger.warning(
                "ESI error %s fetching corporation %s: %s",
                response.response_code,
                self.corporation_id,
                response.error_text(),
            )
            return
        esi_corporation = response.results()
        self.name = esi_corporation["name"]
        self.ticker = esi_corporation["ticker"]
        self.member_count = esi_corporation["member_count"]
        self.date_founded = parse_esi_date(esi_corporation.get("date_founded"))
        esi_alliance_id = esi_corporation.get("alliance_id")
        if esi_alliance_id:
            self.alliance = EveAlliance.objects.filter(
                alliance_id=esi_alliance_id
            ).first()
        else:
            self.alliance = None
        if self.has_alliance_override():
            if self.alliance_override_applies(esi_alliance_id):
                self.alliance = self.alliance_override_to
            else:
                logger.info(
                    "Corporation %s left alliance %s; removing its "
                    "alliance override",
                    self.corporation_id,
                    self.alliance_override_from_id,
                )
                self.alliance_override_from = None
                self.alliance_override_to = None
        if esi_corporation["ceo_id"] > 90000000:
            self.ceo = EveCharacter.objects.get_or_create(
                character_id=esi_corporation["ceo_id"]
            )[0]
        elif esi_corporation["ceo_id"] == 1 and self.id is not None:
            self.delete()
            return
        self.esi_refreshed_at = timezone.now()
        self.save()

    def __str__(self):
        return str(self.name)


class EveCorporationMedia(models.Model):
    """Recruit-facing video, image, or propaganda link for a corporation."""

    YOUTUBE = "youtube"
    IMAGE = "image"
    PROPAGANDA_POST = "propaganda_post"
    KIND_CHOICES = (
        (YOUTUBE, "YouTube"),
        (IMAGE, "Image"),
        (PROPAGANDA_POST, "Propaganda post"),
    )

    corporation = models.ForeignKey(
        EveCorporation, on_delete=models.CASCADE, related_name="media"
    )
    sort_order = models.PositiveIntegerField(default=0)
    kind = models.CharField(max_length=32, choices=KIND_CHOICES)
    url = models.URLField(blank=True)
    post_id = models.IntegerField(null=True, blank=True)
    caption = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.corporation} {self.kind}"


class EveCorporationContract(EsiContractFields):
    """Corporation contract from ESI (esi-contracts.read_corporation_contracts.v1)."""

    corporation = models.ForeignKey(
        EveCorporation, on_delete=models.CASCADE, related_name="contracts"
    )
    # The issuer's EVE character name from ESI POST /universe/names/, stored
    # when freight contracts sync (freight.helpers.issuer_names), so a page
    # never asks ESI. Null: not looked up yet. "": ESI has no name for the
    # id, so it is not asked again.
    issuer_name = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["corporation", "status"]),
            # FreightContract, BuybackContract and the alliance health
            # rollups all filter on the assignee corporation and type; the
            # freight report then takes one status in a completion window.
            models.Index(
                fields=["assignee_id", "type", "status", "date_completed"]
            ),
        ]


class EveCorporationIndustryJob(models.Model):
    """
    Corporation industry job (manufacturing, research, etc.) from ESI.
    Synced from ESI; job_id is the ESI job identifier.
    """

    job_id = models.BigIntegerField(unique=True, db_index=True)
    corporation = models.ForeignKey(
        EveCorporation,
        on_delete=models.CASCADE,
        related_name="industry_jobs",
    )
    activity_id = models.IntegerField(
        help_text="Activity: 1=Manufacturing, 2=Researching TE, 3=Researching ME, etc."
    )
    blueprint_id = models.BigIntegerField()
    blueprint_type_id = models.IntegerField(db_index=True)
    blueprint_location_id = models.BigIntegerField()
    facility_id = models.BigIntegerField()
    location_id = models.BigIntegerField(db_index=True)
    output_location_id = models.BigIntegerField()
    status = models.CharField(max_length=32, db_index=True)
    installer_id = models.BigIntegerField(
        help_text="Character ID that installed the job."
    )
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    duration = models.PositiveIntegerField(help_text="Duration in seconds.")
    completed_date = models.DateTimeField(null=True, blank=True)
    completed_character_id = models.BigIntegerField(null=True, blank=True)
    runs = models.PositiveIntegerField()
    licensed_runs = models.PositiveIntegerField(default=0)
    cost = models.DecimalField(
        max_digits=32, decimal_places=2, null=True, blank=True
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-end_date"]
        indexes = [
            models.Index(fields=["corporation", "status"]),
            models.Index(fields=["status", "blueprint_id"]),
        ]

    def __str__(self):
        return f"Job {self.job_id} ({self.corporation.name}, {self.status})"


class EveCorporationBlueprint(models.Model):
    """
    Corporation blueprint from ESI (esi-corporations.read_blueprints.v1).
    item_id is the blueprint instance ID; type_id is the blueprint type.
    """

    item_id = models.BigIntegerField(db_index=True)
    corporation = models.ForeignKey(
        EveCorporation,
        on_delete=models.CASCADE,
        related_name="blueprints",
    )
    type_id = models.IntegerField(db_index=True)
    location_id = models.BigIntegerField(db_index=True)
    location_flag = models.CharField(max_length=32, db_index=True)
    material_efficiency = models.SmallIntegerField(
        help_text="ME level 0-10; -1 if not researched."
    )
    time_efficiency = models.SmallIntegerField(
        help_text="TE level 0-20; -1 if not researched."
    )
    quantity = models.IntegerField(
        help_text="Copy count; -1 for BPO (original)."
    )
    runs = models.IntegerField(
        help_text="Manufacturing runs left; -1 for BPO."
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = (("corporation", "item_id"),)
        indexes = [models.Index(fields=["corporation", "type_id"])]

    def __str__(self):
        return (
            f"BP {self.item_id} ({self.corporation.name}, type {self.type_id})"
        )


class EveCorporationWalletJournalEntry(models.Model):
    """
    Corporation wallet journal entry from ESI (esi-wallet.read_corporation_wallets.v1).
    Stores all journal entries for PI tax, ratting tax, and other wallet transactions.
    """

    corporation = models.ForeignKey(
        EveCorporation,
        on_delete=models.CASCADE,
        related_name="wallet_journal_entries",
    )
    division = models.PositiveSmallIntegerField(
        help_text="Wallet division 1-7.",
        db_index=True,
    )
    ref_id = models.BigIntegerField(
        help_text="Unique journal entry ID from ESI.",
        db_index=True,
    )
    date = models.DateTimeField(db_index=True)
    ref_type = models.CharField(max_length=64, db_index=True)
    first_party_id = models.BigIntegerField(null=True, blank=True)
    second_party_id = models.BigIntegerField(null=True, blank=True)
    amount = models.DecimalField(
        max_digits=32, decimal_places=2, null=True, blank=True
    )
    balance = models.DecimalField(
        max_digits=32, decimal_places=2, null=True, blank=True
    )
    description = models.TextField(blank=True)
    context_id = models.BigIntegerField(null=True, blank=True)
    context_id_type = models.CharField(max_length=32, blank=True)
    reason = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date"]
        unique_together = (("corporation", "division", "ref_id"),)
        indexes = [
            models.Index(fields=["corporation", "ref_type"]),
            models.Index(fields=["corporation", "date"]),
        ]
        verbose_name = "corporation wallet journal entry"
        verbose_name_plural = "corporation wallet journal entries"

    def __str__(self):
        return (
            f"Journal {self.ref_id} ({self.corporation.name}, "
            f"div {self.division}, {self.ref_type})"
        )


class EveCorporationProject(models.Model):
    """
    An in-game corporation project from ESI (esi-corporations.read_projects.v1).

    The corporation reserves ISK and pays it out per unit of progress. ESI is
    read-only: projects are created and funded in game, and this row mirrors
    the listing plus the detail call. ``kind`` is the configuration's key
    (``capture_fw_complex``, ``destroy_ship``, ``manual`` ...) and
    ``configuration`` keeps the filters under it as ESI returned them.
    """

    project_id = models.UUIDField(primary_key=True)
    corporation = models.ForeignKey(
        EveCorporation,
        on_delete=models.CASCADE,
        related_name="projects",
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    state = models.CharField(max_length=16, db_index=True)
    kind = models.CharField(max_length=32, blank=True, default="")
    configuration = models.JSONField(default=dict, blank=True)
    targets = models.JSONField(
        default=list,
        blank=True,
        help_text="The configuration's filters with names resolved at sync: "
        '[{"kind": "locations", "names": [...]}].',
    )
    career = models.CharField(max_length=32, blank=True, default="")
    creator_id = models.BigIntegerField(null=True, blank=True)
    creator_name = models.CharField(max_length=255, blank=True, default="")
    progress_current = models.BigIntegerField(default=0)
    progress_desired = models.BigIntegerField(default=0)
    reward_initial = models.FloatField(null=True, blank=True)
    reward_remaining = models.FloatField(null=True, blank=True)
    reward_per_contribution = models.FloatField(null=True, blank=True)
    participation_limit = models.BigIntegerField(null=True, blank=True)
    submission_limit = models.BigIntegerField(null=True, blank=True)
    submission_multiplier = models.FloatField(null=True, blank=True)
    created = models.DateTimeField(null=True, blank=True)
    expires = models.DateTimeField(null=True, blank=True)
    finished = models.DateTimeField(null=True, blank=True)
    last_modified = models.DateTimeField(
        help_text="ESI's last_modified; contributions count as a change."
    )
    detail_synced_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the detail and contributors were last fetched; "
        "cleared when a fetch fails so the next sync retries.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-last_modified"]
        indexes = [models.Index(fields=["corporation", "state"])]

    def __str__(self):
        return f"{self.name} ({self.corporation.name}, {self.state})"


class EveCorporationProjectContributor(models.Model):
    """One character's total progress on a corporation project."""

    project = models.ForeignKey(
        EveCorporationProject,
        on_delete=models.CASCADE,
        related_name="contributors",
    )
    character_id = models.BigIntegerField(db_index=True)
    character_name = models.CharField(max_length=255)
    contributed = models.BigIntegerField(default=0)

    class Meta:
        ordering = ["-contributed", "character_name"]
        unique_together = (("project", "character_id"),)

    def __str__(self):
        return f"{self.character_name}: {self.contributed}"


class EveCorporationAllianceHistory(models.Model):
    """Cached ESI corporation alliance-history row (public, no token)."""

    corporation_id = models.BigIntegerField(db_index=True)
    record_id = models.IntegerField()
    alliance_id = models.BigIntegerField(null=True, blank=True)
    start_date = models.DateTimeField()
    is_deleted = models.BooleanField(
        default=False,
        help_text="True if the alliance has been closed (ESI flag).",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["corporation_id", "record_id"],
                name="eveonline_corp_alliance_history_corp_record_uniq",
            )
        ]
        indexes = [
            models.Index(fields=["corporation_id", "start_date"]),
        ]
        ordering = ["-start_date", "-record_id"]
        verbose_name_plural = "Eve corporation alliance histories"

    def __str__(self):
        return (
            f"corp {self.corporation_id} → alliance {self.alliance_id} "
            f"@ {self.start_date} (record {self.record_id})"
        )


class EveCorporationAllianceHistorySync(models.Model):
    """TTL marker for last ESI alliancehistory fetch per corporation."""

    corporation_id = models.BigIntegerField(primary_key=True)
    synced_at = models.DateTimeField()

    def __str__(self):
        return (
            f"corp {self.corporation_id} alliance history @ {self.synced_at}"
        )


class CorporationDiscordInvite(models.Model):
    """A bot DM inviting a corporation member to its Discord server
    (#3639). One per pilot per corporation every INVITE_EVERY_DAYS."""

    NOTE_MAX_LENGTH = 300

    corporation = models.ForeignKey(
        EveCorporation,
        on_delete=models.CASCADE,
        related_name="discord_invites",
    )
    user = models.ForeignKey(
        "auth.User", on_delete=models.CASCADE, related_name="+"
    )
    sent_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    note = models.CharField(max_length=NOTE_MAX_LENGTH, blank=True)
    # The notification idempotency key of the send this invite was part
    # of; its delivery is "<key>:u<user id>".
    delivery_key = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["corporation", "user", "created_at"]),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"invite {self.user_id} to {self.corporation_id}"
