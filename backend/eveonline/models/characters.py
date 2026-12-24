import logging

from django.db import models
from django.contrib.auth.models import User
from esi.models import Token

from eveonline.models.contracts import EsiContractFields

logger = logging.getLogger(__name__)


class EvePlayer(models.Model):
    """Represents an Eve Online player"""

    nickname = models.CharField(max_length=255, unique=True)
    primary_character = models.OneToOneField(
        "EveCharacter", on_delete=models.SET_NULL, null=True
    )
    user = models.OneToOneField(User, on_delete=models.CASCADE, null=True)
    prime_choices = (
        ("US", "US"),
        ("US_AP", "US / AP"),
        ("AP", "AP"),
        ("AP_EU", "AP / EU"),
        ("EU", "EU"),
        ("EU_US", "EU / US"),
    )
    prime_time = models.CharField(
        max_length=16, choices=prime_choices, null=True
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    modified_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        user_name = self.user.username if self.user else "unknown"
        primary_char = (
            self.primary_character.character_name
            if self.primary_character
            else "unknown"
        )
        return f"{user_name} / {primary_char}"


class EveCharacter(models.Model):
    """Character model"""

    class RolesSetBy(models.TextChoices):
        NOBODY = "", "Nobody yet"
        SKILLS = "skills", "Filled in from skills"
        PERSON = "person", "A person"

    character_id = models.IntegerField(unique=True)
    character_name = models.CharField(max_length=255, blank=True)
    corporation_id = models.BigIntegerField(null=True, blank=True)
    alliance_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    faction_id = models.BigIntegerField(null=True, blank=True)
    security_status = models.FloatField(null=True, blank=True)
    token = models.ForeignKey(
        Token, on_delete=models.SET_NULL, null=True, blank=True
    )
    exempt = models.BooleanField(default=False)
    esi_suspended = models.BooleanField(default=False)
    # Set when ESI returns 404 "Character has been deleted!"; skip future public ESI.
    esi_deleted = models.BooleanField(default=False, db_index=True)
    esi_deleted_at = models.DateTimeField(null=True, blank=True)
    esi_token_level = models.CharField(max_length=40, null=True, blank=True)
    esi_scope_groups = models.JSONField(default=list, blank=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    medical_clone_location_id = models.BigIntegerField(null=True, blank=True)
    medical_clone_location_name = models.CharField(
        max_length=255, blank=True, default=""
    )
    # ESI /characters/{id}/implants/ — currently worn (medical or jump body).
    # Used when no jump clone is marked is_active (home/medical body).
    active_implants = models.JSONField(default=list, blank=True)
    clones_synced_at = models.DateTimeField(null=True, blank=True)
    # Raw standing toward the Minmatar Republic (-10..10); null until a
    # token with esi-characters.read_standings.v1 has been read (#3191).
    minmatar_standing = models.FloatField(null=True, blank=True)
    standings_synced_at = models.DateTimeField(null=True, blank=True)
    corporation_history_synced_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When ESI corporation history was last synced for this character.",
    )
    # Who chose the character's roles (EveCharacterTag). Roles are only filled
    # in from skills while this is empty and the character has none.
    roles_set_by = models.CharField(
        max_length=10,
        choices=RolesSetBy.choices,
        default=RolesSetBy.NOBODY,
        db_default="",
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return str(self.character_name)

    def summary(self):
        return f"{self.character_name} ({self.character_id})"

    @property
    def is_primary(self) -> bool:
        if not self.user:
            return False
        try:
            player = self.user.eveplayer
            return player.primary_character == self
        except EvePlayer.DoesNotExist:
            return False

    class Meta:
        indexes = [
            models.Index(fields=["character_name"]),
            models.Index(fields=["user"]),
        ]


class EveCharacterCorporationHistory(models.Model):
    """One ESI corporation-membership row for a character, with join-time enrichment."""

    character = models.ForeignKey(
        EveCharacter,
        on_delete=models.CASCADE,
        related_name="corporation_history",
    )
    record_id = models.IntegerField(
        help_text="ESI record_id; canonical order when start_date ties."
    )
    corporation_id = models.BigIntegerField(db_index=True)
    start_date = models.DateTimeField()
    is_deleted = models.BooleanField(
        default=False,
        help_text="True if the corporation has been deleted (ESI flag).",
    )
    alliance_id = models.BigIntegerField(null=True, blank=True)
    faction_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "record_id"],
                name="eveonline_char_corp_history_character_record_uniq",
            )
        ]
        indexes = [
            models.Index(fields=["character", "start_date"]),
        ]
        ordering = ["-start_date", "-record_id"]
        verbose_name_plural = "Eve character corporation histories"

    def __str__(self):
        return (
            f"{self.character.character_id} → corp {self.corporation_id} "
            f"@ {self.start_date} (record {self.record_id})"
        )


class EveTag(models.Model):
    title = models.CharField(max_length=40, default="TBC")
    description = models.CharField(max_length=255)
    image_name = models.CharField(max_length=255, null=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)


class EveCharacterTag(models.Model):
    character = models.ForeignKey(EveCharacter, on_delete=models.CASCADE)
    tag = models.ForeignKey(EveTag, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        unique_together = (("character", "tag"),)


class EveCharacterLog(models.Model):
    username = models.CharField(max_length=255)
    character_name = models.CharField(max_length=255)
    added = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)


class EveCharacterSkill(models.Model):
    skill_id = models.IntegerField()
    skill_name = models.CharField(max_length=255)
    skill_points = models.IntegerField()
    skill_level = models.IntegerField()
    character = models.ForeignKey("EveCharacter", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        indexes = [
            # Who has a skill, across every character: the character sync's
            # mining-skill audience. The table holds every skill of every
            # character, so without this it is read in full.
            models.Index(fields=["skill_id", "skill_level", "character"]),
        ]


class EveCharacterKillmail(models.Model):
    id = models.BigIntegerField(primary_key=True)
    killmail_id = models.BigIntegerField()
    killmail_hash = models.CharField(max_length=255)
    killmail_time = models.DateTimeField()
    solar_system_id = models.BigIntegerField()
    ship_type_id = models.BigIntegerField()
    victim_character_id = models.BigIntegerField(null=True)
    victim_corporation_id = models.BigIntegerField(null=True)
    victim_alliance_id = models.BigIntegerField(null=True)
    victim_faction_id = models.BigIntegerField(null=True)
    attackers = models.TextField()
    items = models.TextField()
    character = models.ForeignKey("EveCharacter", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        indexes = [models.Index(fields=["killmail_time"])]


class EveCharacterKillmailAttacker(models.Model):
    killmail = models.ForeignKey(
        "EveCharacterKillmail", on_delete=models.CASCADE, db_index=True
    )
    character_id = models.BigIntegerField(null=True, db_index=True)
    corporation_id = models.BigIntegerField(null=True)
    alliance_id = models.BigIntegerField(null=True)
    faction_id = models.BigIntegerField(null=True)
    ship_type_id = models.BigIntegerField(null=True, db_index=True)


class EveCharacterAsset(models.Model):
    type_id = models.IntegerField(db_index=True)
    type_name = models.CharField(max_length=255)
    location_id = models.BigIntegerField(db_index=True)
    location_name = models.CharField(max_length=255)
    updated = models.DateTimeField(null=True, auto_now=True)
    item_id = models.BigIntegerField(null=True, db_index=True)
    character = models.ForeignKey("EveCharacter", on_delete=models.CASCADE)
    # The station or structure, also for what lies in a container or an asset
    # safety wrap there. Null until the assets are read again.
    root_location_id = models.BigIntegerField(null=True, blank=True)
    # In an asset safety wrap, which its pilot has to free in game.
    in_asset_safety = models.BooleanField(default=False, db_default=False)
    # When the site first saw the ship at this place. ESI doesn't say how
    # long it has been there.
    here_since = models.DateTimeField(null=True, blank=True)
    # Packaged ships of a kind stack. Older readers count rows.
    quantity = models.PositiveIntegerField(default=1, db_default=1)


class EveCharacterContract(EsiContractFields):
    """Character contract from ESI (esi-contracts.read_character_contracts.v1)."""

    character = models.ForeignKey("EveCharacter", on_delete=models.CASCADE)
    # When the items were read (EveCharacterContractItem). Items can't change
    # once a contract is issued, so they are read once; null means not yet.
    items_fetched_at = models.DateTimeField(null=True, blank=True)
    # Item reads ESI refused for this contract (4xx other than 404, 420,
    # 429). After three it is marked read with no items. db_default so the
    # previous release's inserts work during the deploy.
    items_failures = models.PositiveSmallIntegerField(default=0, db_default=0)

    class Meta:
        indexes = [models.Index(fields=["character", "status"])]


class EveCharacterContractItem(models.Model):
    """One item line of a character contract
    (esi-contracts.read_character_contracts.v1). ``is_included`` is true for
    what the issuer gives and false for what they ask for in return."""

    contract = models.ForeignKey(
        EveCharacterContract,
        on_delete=models.CASCADE,
        related_name="items",
        # The unique (contract, record_id) index leads with it.
        db_index=False,
    )
    record_id = models.BigIntegerField()
    type_id = models.IntegerField()
    quantity = models.IntegerField()
    raw_quantity = models.IntegerField(null=True, blank=True)
    is_included = models.BooleanField()
    is_singleton = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["contract", "record_id"],
                name="eveonline_charcontractitem_record",
            )
        ]

    def __str__(self):
        return f"Contract {self.contract_id} item {self.record_id}"


class EveCharacterIndustryJob(models.Model):
    """
    Character industry job (manufacturing, research, etc.) from ESI.
    Synced from ESI; job_id is the ESI job identifier.
    """

    job_id = models.BigIntegerField(unique=True, db_index=True)
    character = models.ForeignKey(
        "EveCharacter",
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
            models.Index(fields=["character", "status"]),
            models.Index(fields=["status", "blueprint_id"]),
        ]

    def __str__(self):
        return f"Job {self.job_id} ({self.character.character_name}, {self.status})"


class EveCharacterBlueprint(models.Model):
    """
    Character blueprint from ESI (esi-characters.read_blueprints.v1).
    item_id is the blueprint instance ID; type_id is the blueprint type.
    """

    item_id = models.BigIntegerField(db_index=True)
    character = models.ForeignKey(
        "EveCharacter",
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
        unique_together = (("character", "item_id"),)
        indexes = [models.Index(fields=["character", "type_id"])]

    def __str__(self):
        return f"BP {self.item_id} ({self.character.character_name}, type {self.type_id})"


class EveCharacterPlanet(models.Model):
    """A character's planetary interaction colony on a specific planet."""

    character = models.ForeignKey(
        "EveCharacter",
        on_delete=models.CASCADE,
        related_name="planets",
    )
    planet_id = models.IntegerField()
    planet_type = models.CharField(max_length=32)
    solar_system_id = models.IntegerField()
    upgrade_level = models.IntegerField(default=0)
    num_pins = models.IntegerField(default=0)
    last_update = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Last time the colony was updated in-game (from ESI).",
    )

    class Meta:
        unique_together = ("character", "planet_id")
        indexes = [
            models.Index(fields=["planet_id"]),
            models.Index(fields=["solar_system_id"]),
        ]

    def __str__(self):
        return f"{self.character.character_name} - Planet {self.planet_id} ({self.planet_type})"


class EveCharacterPlanetOutput(models.Model):
    """
    One output of a character's planetary colony.

    Each row represents a resource that a planet either harvests (extractor)
    or produces (factory).  The industry package queries these rows to find
    characters whose planets supply a given type.

    daily_quantity: estimated units produced or harvested per day, from
    extractor cycle_time/qty_per_cycle and factory schematic cycle + route quantity.
    """

    class OutputType(models.TextChoices):
        HARVESTED = "harvested", "Harvested"
        PRODUCED = "produced", "Produced"

    planet = models.ForeignKey(
        EveCharacterPlanet,
        on_delete=models.CASCADE,
        related_name="outputs",
    )
    eve_type = models.ForeignKey(
        "eveuniverse.EveType",
        on_delete=models.CASCADE,
    )
    output_type = models.CharField(
        max_length=16,
        choices=OutputType.choices,
    )
    daily_quantity = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        default=0,
        help_text="Estimated units produced or harvested per day.",
    )
    extractor_count = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Number of extractor pins for this type (harvested only).",
    )
    factory_count = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Number of end-result factory pins for this type (produced only).",
    )

    class Meta:
        unique_together = ("planet", "eve_type", "output_type")
        indexes = [
            models.Index(fields=["eve_type"]),
            models.Index(fields=["output_type"]),
        ]

    def __str__(self):
        return f"{self.planet} -> {self.eve_type.name} ({self.output_type})"


class EveCharacterClone(models.Model):
    """One jump clone for a character, synced from ESI /clones/."""

    character = models.ForeignKey(
        "EveCharacter",
        on_delete=models.CASCADE,
        related_name="jump_clones",
    )
    clone_id = models.BigIntegerField()
    name = models.CharField(max_length=255, blank=True, default="")
    location_id = models.BigIntegerField(null=True, blank=True)
    location_name = models.CharField(max_length=255, blank=True, default="")
    implants = models.JSONField(default=list, blank=True)
    total_value_isk = models.BigIntegerField(default=0)
    is_active = models.BooleanField(default=False)

    class Meta:
        unique_together = ("character", "clone_id")
        indexes = [
            models.Index(fields=["character"]),
            models.Index(fields=["is_active"]),
        ]

    def __str__(self):
        return (
            f"{self.character.character_name} — {self.name or self.clone_id}"
        )


class EveCharacterMiningEntry(models.Model):
    """
    A single row from a character's personal mining ledger (ESI).

    Each row is one (character, ore-type, day, solar-system) tuple with the
    total units mined.  The industry package queries these rows to find
    characters who mine ores that reprocess into a given mineral.
    """

    character = models.ForeignKey(
        "EveCharacter",
        on_delete=models.CASCADE,
        related_name="mining_entries",
    )
    eve_type = models.ForeignKey(
        "eveuniverse.EveType",
        on_delete=models.CASCADE,
    )
    date = models.DateField()
    quantity = models.BigIntegerField()
    solar_system_id = models.IntegerField()

    class Meta:
        unique_together = ("character", "eve_type", "date", "solar_system_id")
        indexes = [
            models.Index(fields=["eve_type"]),
            models.Index(fields=["date"]),
        ]

    def __str__(self):
        return (
            f"{self.character.character_name} - {self.eve_type.name} "
            f"x{self.quantity} ({self.date})"
        )


class EveCharacterMiningDelta(models.Model):
    """
    What a ledger sync saw a pilot mine since the last sync.

    ESI's ledger is one running total per character, ore, day and system,
    with no time. Each sync stores the increase here with the sync time, so
    the landing page can show "mined 42,000 m³ of Veldspar" at a real time.
    """

    character = models.ForeignKey(
        "EveCharacter",
        on_delete=models.CASCADE,
        related_name="mining_deltas",
    )
    eve_type = models.ForeignKey(
        "eveuniverse.EveType",
        on_delete=models.CASCADE,
    )
    solar_system_id = models.IntegerField()
    quantity = models.BigIntegerField()
    observed_at = models.DateTimeField(db_index=True)

    def __str__(self):
        return f"{self.character_id} +{self.quantity} {self.eve_type_id} @ {self.observed_at:%Y-%m-%d %H:%M}"


class EveCharacterSkillset(models.Model):
    progress = models.FloatField()
    missing_skills = models.TextField(blank=True)
    character = models.ForeignKey("EveCharacter", on_delete=models.CASCADE)
    eve_skillset = models.ForeignKey("EveSkillset", on_delete=models.CASCADE)


class EveSkillset(models.Model):
    name = models.CharField(max_length=255)
    skills = models.TextField(blank=True)
    total_skill_points = models.BigIntegerField()
    # A retired plan is hidden from pilots and cannot be newly linked, but
    # keeps its progress rows and links (a plan is never silently lost).
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return str(self.name)

    @staticmethod
    def roman_number_to_int(s):
        roman = {
            "I": 1,
            "V": 5,
            "X": 10,
            "L": 50,
            "C": 100,
            "D": 500,
            "M": 1000,
            "IV": 4,
            "IX": 9,
            "XL": 40,
            "XC": 90,
            "CD": 400,
            "CM": 900,
        }
        i, num = 0, 0
        while i < len(s):
            if i + 1 < len(s) and s[i : i + 2] in roman:
                num += roman[s[i : i + 2]]
                i += 2
            else:
                num += roman[s[i]]
                i += 1
        return num

    def save(self, *args, **kwargs):
        if self.skills:
            parsed_skills = []
            for skill in self.skills.split("\n"):
                skill = skill.strip()
                if not skill:
                    continue
                skill_parts = skill.split(" ")
                skill_name = " ".join(skill_parts[:-1])
                skill_level = skill_parts[-1]
                if skill_level.isnumeric():
                    parsed_skills.append(f"{skill_name} {skill_level}")
                else:
                    parsed_skills.append(
                        f"{skill_name} {self.roman_number_to_int(skill_level)}"
                    )
            self.skills = "\n".join(parsed_skills)
        super().save(*args, **kwargs)
