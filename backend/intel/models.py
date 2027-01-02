import secrets

from django.contrib.auth.models import User
from django.db import models

from app.models import MinmatarSoftDeleteModel


def new_public_id() -> str:
    return secrets.token_urlsafe(8)


class IntelReport(models.Model):
    """A d-scan or Local list a pilot shared to the alliance intel sheet."""

    class Kind(models.TextChoices):
        DSCAN = "dscan", "D-scan"
        LOCAL = "local", "Local"

    # Shared links use this, not the row id, so reports can't be walked.
    public_id = models.CharField(
        max_length=16, unique=True, default=new_public_id, editable=False
    )
    kind = models.CharField(max_length=8, choices=Kind.choices)
    solar_system_id = models.BigIntegerField(null=True, blank=True)
    system_name = models.CharField(max_length=64, blank=True, default="")
    reporter = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="intel_reports",
    )
    reporter_name = models.CharField(max_length=64, blank=True, default="")
    note = models.CharField(max_length=200, blank=True, default="")
    raw = models.TextField()
    # The parsed breakdown (services.ships.summarize_dscan /
    # services.local.summarize_local), computed once when shared.
    summary = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["solar_system_id", "kind", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.system_name} {self.public_id}"


class IntelEntity(models.Model):
    """An alliance, corporation or character the affiliation database knows.

    Groups (alliances, and corporations outside an alliance) are queued for
    an investigation of their kill history when we keep seeing them.
    Characters only get a row once they have an affiliation to record.
    """

    class Kind(models.TextChoices):
        ALLIANCE = "alliance", "Alliance"
        CORPORATION = "corporation", "Corporation"
        CHARACTER = "character", "Character"
        # Ours, not EVE's: many alliances under one standing. Its alliances
        # are in IntelCoalitionMember and its eve_id is its own pk.
        COALITION = "coalition", "Coalition"

    class Status(models.TextChoices):
        NEW = "new", "New"
        QUEUED = "queued", "Queued"
        INVESTIGATING = "investigating", "Investigating"
        DONE = "done", "Investigated"
        FAILED = "failed", "Failed"

    kind = models.CharField(max_length=16, choices=Kind.choices)
    eve_id = models.BigIntegerField()
    name = models.CharField(max_length=128, blank=True, default="")
    # Times we saw the group in the feed or a Local report (see
    # intel.affiliations.sightings); orders the investigation queue.
    sightings = models.PositiveIntegerField(default=0)
    first_seen_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.NEW
    )
    # Higher runs first; "Investigate now" and a strong partner of a
    # finished investigation raise it.
    priority = models.IntegerField(default=0)
    queued_at = models.DateTimeField(null=True, blank=True)
    investigated_at = models.DateTimeField(null=True, blank=True)
    # The militia most of its sampled kills were flown in, if any.
    faction_id = models.IntegerField(null=True, blank=True)
    # Corporations: ESI alliance history, newest first, as
    # [{"alliance_id", "start_date"}].
    alliance_history = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "eve_id"], name="intel_entity_kind_eve_id"
            )
        ]
        indexes = [
            models.Index(fields=["status", "-priority", "-sightings"]),
            models.Index(fields=["eve_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.name or self.eve_id}"


class IntelSampleMonth(models.Model):
    """How much of one group's month an investigation sampled."""

    entity = models.ForeignKey(
        IntelEntity, on_delete=models.CASCADE, related_name="sample_months"
    )
    month = models.DateField()  # the 1st
    kills = models.PositiveIntegerField(default=0)
    losses = models.PositiveIntegerField(default=0)
    # A month that had ended when it was sampled is never fetched again.
    complete = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["entity", "month"], name="intel_sample_month_unique"
            )
        ]


class IntelCoAttack(models.Model):
    """Evidence for one month: who was on a group's kills and losses.

    ``shared`` counts the group's sampled kills the partner was also on,
    ``militia_shared`` the ones where both flew for the same militia, and
    ``against`` the group's sampled losses the partner shot. A character
    partner is someone outside the group; ``partner_group`` is the alliance
    or corporation they flew for on their last shared kill.
    """

    entity = models.ForeignKey(
        IntelEntity, on_delete=models.CASCADE, related_name="co_attacks"
    )
    month = models.DateField()
    partner_kind = models.CharField(
        max_length=16, choices=IntelEntity.Kind.choices
    )
    partner_id = models.BigIntegerField()
    partner_group = models.BigIntegerField(null=True, blank=True)
    shared = models.PositiveIntegerField(default=0)
    militia_shared = models.PositiveIntegerField(default=0)
    against = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["entity", "month", "partner_kind", "partner_id"],
                name="intel_co_attack_unique",
            )
        ]
        indexes = [
            models.Index(fields=["partner_kind", "partner_id"]),
        ]


class IntelBloc(models.Model):
    """A real-world group, named by us: an alliance and everyone it runs.

    The anchor is the group the bloc is named after; it belongs to the bloc
    without an affiliation row. A bloc scoring made shows in the tools once
    it has a live affiliation; one the intel team made always does.
    """

    name = models.CharField(max_length=128)
    anchor = models.OneToOneField(
        IntelEntity,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="anchored_bloc",
    )
    notes = models.TextField(blank=True, default="")
    manual = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return str(self.name)


class IntelAffiliation(models.Model):
    """Who really belongs to a bloc, and how sure we are.

    Inferred rows are suggestions until someone on the intel team confirms
    or rejects them. A rejection sticks: scoring never suggests it again.
    ``last_month`` is the last month with evidence; an inferred row with
    none for six months is marked ended (a former pet or associate).
    """

    class Relation(models.TextChoices):
        PET = "pet", "Pet"
        ALT = "alt", "Alt alliance"
        ALLY = "ally", "Ally"
        ASSOCIATE = "associate", "Associate"
        MEMBER = "member", "Member"

    class Status(models.TextChoices):
        SUGGESTED = "suggested", "Suggested"
        CONFIRMED = "confirmed", "Confirmed"
        REJECTED = "rejected", "Rejected"

    class Source(models.TextChoices):
        INFERRED = "inferred", "Inferred"
        MANUAL = "manual", "Manual"

    entity = models.ForeignKey(
        IntelEntity, on_delete=models.CASCADE, related_name="affiliations"
    )
    bloc = models.ForeignKey(
        IntelBloc, on_delete=models.CASCADE, related_name="affiliations"
    )
    relation = models.CharField(max_length=16, choices=Relation.choices)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.SUGGESTED
    )
    source = models.CharField(
        max_length=16, choices=Source.choices, default=Source.INFERRED
    )
    confidence = models.FloatField(default=0)
    # What the scorer saw: shares, months together, kills against, the
    # partner it leans on, alliance history. Shown as the "why".
    evidence = models.JSONField(default=dict, blank=True)
    first_month = models.DateField(null=True, blank=True)
    last_month = models.DateField(null=True, blank=True)
    ended = models.BooleanField(default=False)
    decided_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["entity", "bloc"], name="intel_affiliation_unique"
            )
        ]
        indexes = [models.Index(fields=["status", "-confidence"])]

    def __str__(self) -> str:
        return f"{self.entity} → {self.bloc} ({self.relation})"


class CapitalTarget(models.Model):
    """An alliance whose capital pilots FCs track.

    Removing one only turns it off: its pilots stay known.
    """

    alliance_id = models.BigIntegerField(unique=True)
    name = models.CharField(max_length=128)
    added_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    is_active = models.BooleanField(default=True)
    # Who stopped tracking it, and when, so a vanished target can be traced.
    stopped_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    stopped_at = models.DateTimeField(null=True, blank=True)
    founded_on = models.DateField(null=True, blank=True)
    # The oldest month read so far; history is walked newest first.
    history_cursor = models.DateField(null=True, blank=True)
    history_complete = models.BooleanField(default=False)
    synced_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return str(self.name)


class CapitalPilot(models.Model):
    """A character seen flying a capital. Kept whatever alliance they join."""

    character_id = models.BigIntegerField(unique=True)
    name = models.CharField(max_length=128, blank=True, default="")
    corporation_id = models.BigIntegerField(null=True, blank=True)
    alliance_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    # Named by the affiliation job, so a page never waits on ESI for them.
    corporation_name = models.CharField(max_length=128, blank=True, default="")
    alliance_name = models.CharField(max_length=128, blank=True, default="")
    # The latest month with a kill or loss in any ship.
    activity_month = models.DateField(null=True, blank=True)
    activity_checked_at = models.DateTimeField(null=True, blank=True)
    history_read_at = models.DateTimeField(null=True, blank=True)
    affiliation_checked_at = models.DateTimeField(null=True, blank=True)
    # Capital ship group ids this pilot has lost, from zKill's stats.
    lost_groups = models.JSONField(default=list, blank=True)
    # Summed up from the sightings, so a page never reads them all.
    hull_groups = models.JSONField(default=list, blank=True)
    last_capital_at = models.DateTimeField(null=True, blank=True)
    time_zone = models.CharField(max_length=2, blank=True, default="")
    # zKill refused this pilot; leave them alone for a while.
    failed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return str(self.name or self.character_id)


class CapitalSighting(models.Model):
    """One killmail on which a pilot flew a capital."""

    pilot = models.ForeignKey(
        CapitalPilot, on_delete=models.CASCADE, related_name="sightings"
    )
    killmail_id = models.BigIntegerField()
    ship_type_id = models.BigIntegerField()
    group_id = models.IntegerField()
    killed_at = models.DateTimeField()
    is_loss = models.BooleanField(default=False)
    # The alliance flown for on that mail.
    alliance_id = models.BigIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["pilot", "killmail_id"], name="capital_sighting_unique"
            )
        ]
        indexes = [
            models.Index(
                fields=["alliance_id", "pilot"],
                name="capital_sighting_alliance",
            )
        ]

    def __str__(self) -> str:
        return f"{self.pilot_id} {self.killmail_id}"


class IntelStanding(models.Model):
    """Where the alliance stands with one group (/intel/affiliations/)."""

    class Standing(models.TextChoices):
        FRIEND = "friend", "Friend"
        FRENEMY = "frenemy", "Frenemy"
        DEVELOPING = "developing", "Developing"
        ENEMY = "enemy", "Enemy"
        NEUTRAL = "neutral", "Neutral"

    entity = models.OneToOneField(
        IntelEntity, on_delete=models.CASCADE, related_name="standing"
    )
    standing = models.CharField(max_length=16, choices=Standing.choices)
    talking_about = models.CharField(
        max_length=80,
        blank=True,
        default="",
        db_default="",
        help_text="While developing only. Everyone who sees the list reads it.",
    )
    set_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.entity}: {self.standing}"


class IntelCoalitionMember(models.Model):
    """An alliance in a coalition, which a person made.

    Not a bloc: ``IntelBloc`` is a guess from kills. The coalition is an
    ``IntelEntity``, so it holds a standing and records as any group does,
    and they count for every alliance in it (``intel.standings.members``).
    """

    coalition = models.ForeignKey(
        IntelEntity,
        on_delete=models.CASCADE,
        related_name="coalition_members",
    )
    # In one coalition at most.
    entity = models.OneToOneField(
        IntelEntity,
        on_delete=models.CASCADE,
        related_name="coalition_membership",
    )
    # The first one's logo is the coalition's.
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["position"]

    def __str__(self) -> str:
        return f"{self.entity} in {self.coalition}"


class IntelContactList(models.Model):
    """An alliance's contacts in EVE, as they were last read
    (``intel.standings.agreements``)."""

    alliance_id = models.BigIntegerField(unique=True)
    read_at = models.DateTimeField()
    # {"alliance:99000001": 10.0, "corporation:98000001": -5.0}
    standings = models.JSONField(default=dict, blank=True)
    # {"98000001": 99000001}: corporations in an agreement, and the alliance
    # they are in (None for no alliance).
    alliances = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        return f"Contacts of {self.alliance_id}"


class IntelRecord(MinmatarSoftDeleteModel):
    """One thing we wrote down about a group, and who may see it.

    A structure, staging, ship cache, agreement, contact or note. They share a table so
    that who can see them is decided once
    (``intel.standings.access.visible_records``): read them through that,
    never through ``objects``, in anything that answers a pilot.
    """

    class Kind(models.TextChoices):
        STRUCTURE = "structure", "Structure"
        STAGING = "staging", "Staging"
        SHIP_CACHE = "ship_cache", "Ship cache"
        AGREEMENT = "agreement", "Agreement"
        CONTACT = "contact", "Contact"
        NOTE = "note", "Note"

    class Audience(models.TextChoices):
        ALLIANCE = "alliance", "Everyone in the alliance"
        # Recon reads these too, whenever they were saved.
        FLEET_COMMANDERS = "fleet_commanders", "Fleet Commanders and Recon"
        DIPLOMATS = "diplomats", "Diplomats"
        # Agreements only, which have those of Alliance and these
        # (``intel.standings.access.AGREEMENT_AUDIENCES``).
        MEMBERS = "members", "Alliance, no trials"
        LEADERS = "leaders", "CEOs and directors"
        STRATEGIC = "strategic", "Strat FCs, executors and Diplomats"

    class Purpose(models.TextChoices):
        MAIN = "main", "Main staging"
        CAPITALS = "capitals", "Capitals"
        MILITIA = "militia", "Militia fleets"
        OTHER = "other", "Other"

    entity = models.ForeignKey(
        IntelEntity, on_delete=models.CASCADE, related_name="records"
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    audience = models.CharField(max_length=20, choices=Audience.choices)
    # Structures, stagings and ship caches.
    solar_system_id = models.BigIntegerField(null=True, blank=True)
    system_name = models.CharField(max_length=64, blank=True, default="")
    place = models.CharField(max_length=100, blank=True, default="")
    # Structures.
    type_id = models.BigIntegerField(null=True, blank=True)
    # Stagings.
    purpose = models.CharField(
        max_length=16, choices=Purpose.choices, blank=True, default=""
    )
    # Ship caches: [{"type_id", "name", "count"}], biggest ships first.
    ships = models.JSONField(default=list, blank=True)
    # Agreements: the other groups in it (an agreement is about each of them
    # as much as about ``entity``), what each side promised
    # (``intel.standings.promises``), whether we set each other blue in EVE,
    # its last day, and who we agreed it with.
    parties = models.ManyToManyField(
        IntelEntity, blank=True, related_name="shared_records"
    )
    we_promised = models.JSONField(null=True, blank=True)
    they_promised = models.JSONField(null=True, blank=True)
    blue = models.BooleanField(default=False, db_default=False)
    until = models.DateField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    agreed_with = models.CharField(
        max_length=100, blank=True, default="", db_default=""
    )
    # Notes, and anything else that was agreed.
    text = models.TextField(blank=True, default="")
    # Contacts: their pilot, what they do, and who on our side talks to them.
    character_id = models.BigIntegerField(null=True, blank=True)
    character_name = models.CharField(max_length=64, blank=True, default="")
    role = models.CharField(max_length=100, blank=True, default="")
    discord_name = models.CharField(max_length=100, blank=True, default="")
    our_character_id = models.BigIntegerField(null=True, blank=True)
    our_character_name = models.CharField(
        max_length=64, blank=True, default=""
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["entity", "kind"])]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} of {self.entity}"


class IntelGroupRead(models.Model):
    """What the kills of a group told us, rebuilt after each read
    (``intel.standings.kills``) and served as it is."""

    entity = models.OneToOneField(
        IntelEntity, on_delete=models.CASCADE, related_name="group_read"
    )
    # When an FC last opened the page of a group without a standing.
    wanted_at = models.DateTimeField(null=True, blank=True)
    # A read that failed has tried and not finished.
    tried_at = models.DateTimeField(null=True, blank=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    # Every kill since then is in IntelGroupKillmail.
    covered_from = models.DateTimeField(null=True, blank=True)
    # [{"system_id", "name", "kills"}], most kills first.
    fights_in = models.JSONField(default=list, blank=True)
    # What they probably own: intel.standings.evidence.Finding as dicts.
    findings = models.JSONField(default=list, blank=True)

    def __str__(self) -> str:
        return f"Kills of {self.entity}"


class IntelGroupKillmail(models.Model):
    """One killmail of a group with a standing, cut down to what the
    recommendations need. Old ones are deleted."""

    entity = models.ForeignKey(
        IntelEntity, on_delete=models.CASCADE, related_name="group_killmails"
    )
    killmail_id = models.BigIntegerField()
    # Theirs, or one they were on.
    lost = models.BooleanField()
    killed_at = models.DateTimeField(db_index=True)
    solar_system_id = models.BigIntegerField()
    # zKillboard's nearest moon, planet, station or gate.
    location_id = models.BigIntegerField(null=True, blank=True)
    victim_type_id = models.BigIntegerField()
    # Their pilots on it: [[character id, ship type id]].
    pilots = models.JSONField(default=list, blank=True)
    # Nobody had more pilots on the kill than they did.
    led = models.BooleanField(default=False)
    # The other side: who destroyed it, or whose it was.
    other_kind = models.CharField(max_length=16, blank=True, default="")
    other_id = models.BigIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["entity", "killmail_id", "lost"],
                name="unique_group_killmail",
            )
        ]
        indexes = [
            models.Index(fields=["entity", "killed_at"]),
            models.Index(fields=["location_id", "lost"]),
        ]

    def __str__(self) -> str:
        return f"{self.killmail_id} of {self.entity}"


class IntelRecommendationDecision(models.Model):
    """What an FC said about one recommendation. Undoing it deletes the row."""

    class Verdict(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        REJECTED = "rejected", "Not theirs"

    entity = models.ForeignKey(
        IntelEntity,
        on_delete=models.CASCADE,
        related_name="recommendation_decisions",
    )
    key = models.CharField(max_length=200)
    verdict = models.CharField(max_length=16, choices=Verdict.choices)
    # The recommendation as it was shown.
    finding = models.JSONField(default=dict)
    # The IntelRecords a confirmation saved, which undoing removes.
    record_ids = models.JSONField(default=list, blank=True)
    decided_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["entity", "key"], name="unique_recommendation_decision"
            )
        ]

    def __str__(self) -> str:
        return f"{self.key} of {self.entity}: {self.verdict}"
