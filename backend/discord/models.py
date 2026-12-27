"""Database models for Discord integration"""

import logging

import requests
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.db import models

from discord.client import DiscordClient
from discord.forwarding.matching import (
    SINGLE_CHANNEL_EVENTS,
    Event,
    Owner,
    rule_problem,
)

# Create your models here.
discord = DiscordClient()
logger = logging.getLogger(__name__)


class DiscordUser(models.Model):
    """Representation of an external Discord user"""

    id = models.BigIntegerField(primary_key=True)
    discord_tag = models.CharField(max_length=100)
    avatar = models.CharField(max_length=100, blank=True, null=True)
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="discord_user"
    )
    nickname = models.CharField(max_length=100, blank=True, null=True)
    # The pilot's pick for the name shown on Discord; empty means the main.
    nickname_character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    is_down_under = models.BooleanField(default=False)
    dress_wearer = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return str(self.discord_tag)


class DiscordRole(models.Model):
    """Representation of an external Discord role on a Discord server"""

    role_id = models.BigIntegerField(blank=True, unique=True)
    name = models.CharField(max_length=100)
    members = models.ManyToManyField(DiscordUser, related_name="groups")
    group = models.OneToOneField(
        Group, on_delete=models.CASCADE, related_name="discord_group"
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self) -> str:
        return str(self.name)

    def delete(self, *args, **kwargs):
        if self.role_id:
            try:
                discord.delete_role(self.role_id)
            except requests.HTTPError as e:
                logger.warning(
                    "Could not delete Discord role %s (id=%s): %s",
                    self.name,
                    self.role_id,
                    e,
                )
        super().delete(*args, **kwargs)

    class Meta:
        indexes = [
            models.Index(fields=["role_id"]),
        ]


class DiscordChannelActivityRecord(models.Model):
    TEXT_MESSAGE = "text_message"
    VOICE_MINUTE = "voice_minute"

    ACTIVITY_TYPE_CHOICES = [
        (TEXT_MESSAGE, "Text message"),
        (VOICE_MINUTE, "Voice minute"),
    ]

    created_on = models.DateTimeField(auto_now_add=True)
    activity_type = models.CharField(
        max_length=32, choices=ACTIVITY_TYPE_CHOICES
    )
    username = models.CharField(max_length=255)
    quantity = models.IntegerField(
        help_text="Minutes for voice activity, message count for text activity."
    )
    channel_id = models.BigIntegerField(null=True, blank=True)
    channel_name = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["created_on"], name="created_on_idx"),
            models.Index(fields=["username"], name="username_idx"),
            models.Index(
                fields=["channel_id", "created_on"],
                name="channel_created_on_idx",
            ),
            models.Index(
                fields=["activity_type", "created_on"],
                name="activity_type_created_on_idx",
            ),
        ]


class DiscordGuild(models.Model):
    guild_id = models.BigIntegerField(unique=True)
    name = models.CharField(max_length=255)
    is_primary = models.BooleanField(
        default=False,
        help_text="Matches DISCORD_GUILD_ID in application settings.",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Bot was present in this guild on the last sync.",
    )
    last_seen_at = models.DateTimeField(null=True, blank=True)
    # From the last role snapshot. False until the bot has Manage Roles
    # (or Administrator) on this server. The reconciler skips it until then.
    # db_default keeps inserts from code that predates these columns working.
    can_manage_roles = models.BooleanField(default=False, db_default=False)
    # From the same snapshot: the bot holds the Administrator permission.
    bot_is_administrator = models.BooleanField(default=False, db_default=False)
    # When the snapshot last finished, including a permission failure.
    # Empty while a connect is still waiting on Discord.
    roles_checked_at = models.DateTimeField(null=True, blank=True)
    # id, name, position, managed, assignable. Role ids are strings:
    # snowflakes do not fit in a JavaScript number.
    roles = models.JSONField(default=list, blank=True, db_default=[])
    # Who may stay on a corporation's server (discord.guild_access). Blank
    # means anyone. The bot only removes people with Kick Members, and only
    # after they have been on the pending list for member_grace_hours.
    MEMBER_POLICY_OFF = ""
    MEMBER_POLICY_CORPORATION = "corporation"
    MEMBER_POLICY_ALLIANCE = "alliance"
    MEMBER_POLICY_CHOICES = [
        (MEMBER_POLICY_OFF, "Anyone"),
        (MEMBER_POLICY_CORPORATION, "Corporation members only"),
        (MEMBER_POLICY_ALLIANCE, "Alliance members only"),
    ]
    # Stop posting to a corporation's channel while anyone who shouldn't see
    # it can (discord.channel_exposure).
    pause_exposed_channels = models.BooleanField(
        default=False, db_default=False
    )
    exposure_checked_at = models.DateTimeField(null=True, blank=True)
    exposure_check_failed = models.BooleanField(
        default=False, db_default=False
    )
    member_policy = models.CharField(
        max_length=16,
        choices=MEMBER_POLICY_CHOICES,
        blank=True,
        default="",
        db_default="",
    )
    # What the hourly pass does with people the policy doesn't allow.
    # Blank: nothing (the policy only decides which roles Settings offers).
    MEMBER_ACTION_OFF = ""
    MEMBER_ACTION_NOTIFY = "notify"
    MEMBER_ACTION_REMOVE = "remove"
    MEMBER_ACTION_CHOICES = [
        (MEMBER_ACTION_OFF, "Leave them"),
        (MEMBER_ACTION_NOTIFY, "Tell the CEO"),
        (MEMBER_ACTION_REMOVE, "Remove them"),
    ]
    member_action = models.CharField(
        max_length=16,
        choices=MEMBER_ACTION_CHOICES,
        blank=True,
        default="",
        db_default="",
    )
    member_grace_hours = models.PositiveSmallIntegerField(
        default=24, db_default=24
    )
    # From the last role snapshot, like can_manage_roles.
    can_kick_members = models.BooleanField(default=False, db_default=False)
    members_checked_at = models.DateTimeField(null=True, blank=True)
    members_last_removed = models.PositiveIntegerField(default=0, db_default=0)
    # Set when one pass would remove more people than the safety limit.
    # Nobody is removed until a director approves; the approval covers
    # everyone flagged before it.
    members_held_at = models.DateTimeField(null=True, blank=True)
    members_held_count = models.PositiveIntegerField(default=0, db_default=0)
    members_approved_at = models.DateTimeField(null=True, blank=True)
    # Off by default. When on, a linked account that was in the corporation
    # and is no longer in it or an alliance member loses every role the bot
    # can remove, not only the mapped ones, after member_grace_hours
    # (discord.guild_departures). They stay on the server; the member
    # policy decides about kicking.
    strip_roles_on_leave = models.BooleanField(default=False, db_default=False)
    # The same safety brake as the member policy: a pass that would strip
    # too many people waits for a director. An approval covers the people
    # flagged before it, up to the held count.
    roles_strip_held_at = models.DateTimeField(null=True, blank=True)
    roles_strip_held_count = models.PositiveIntegerField(
        default=0, db_default=0
    )
    roles_strip_approved_at = models.DateTimeField(null=True, blank=True)
    roles_strip_checked_at = models.DateTimeField(null=True, blank=True)
    roles_strip_last_count = models.PositiveIntegerField(
        default=0, db_default=0
    )
    # Who is on the server (DiscordGuildMember), read by Celery
    # (discord.guild_members). False after a failed or empty read: the
    # stored rows are then not used, so nobody reads as missing (#3639).
    member_list_read_at = models.DateTimeField(null=True, blank=True)
    member_list_ok = models.BooleanField(default=False, db_default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return str(self.name)


class DiscordGuildMember(models.Model):
    """One account on a server at the last member read. Replaced whole by
    discord.guild_members; read only while the guild's member_list_ok."""

    guild = models.ForeignKey(
        DiscordGuild, on_delete=models.CASCADE, related_name="members"
    )
    discord_id = models.BigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["guild", "discord_id"],
                name="discord_guild_member_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.discord_id} on {self.guild_id}"


class DiscordRoleMapping(models.Model):
    """One existing Discord role standing in for a membership state.

    Corporation and tribe servers share this table. The alliance Discord
    and a Fishermen server are never mapped here. The reconciler only adds
    and removes these roles for linked accounts.
    """

    STATE_MEMBER = "member"
    STATE_DIRECTOR = "director"
    STATE_RECRUITER = "recruiter"
    STATE_STRUCTURE_MANAGER = "structure_manager"
    STATE_ALLIANCE_MEMBER = "alliance_member"
    STATE_CHOICES = [
        (STATE_MEMBER, "Member"),
        (STATE_DIRECTOR, "Director"),
        (STATE_RECRUITER, "Recruiter"),
        (STATE_STRUCTURE_MANAGER, "Structure manager"),
        (STATE_ALLIANCE_MEMBER, "Alliance member"),
    ]

    PROBLEM_MISSING = "missing"
    PROBLEM_ABOVE_BOT = "above_bot"

    guild = models.ForeignKey(
        DiscordGuild,
        on_delete=models.CASCADE,
        related_name="role_mappings",
    )
    state = models.CharField(max_length=32, choices=STATE_CHOICES)
    role_id = models.BigIntegerField()
    # missing: the role is gone. above_bot: the bot cannot assign it.
    problem = models.CharField(max_length=16, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["guild", "state"],
                name="discord_role_mapping_guild_state",
            ),
            models.UniqueConstraint(
                fields=["guild", "role_id"],
                name="discord_role_mapping_guild_role",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.guild_id} {self.state} -> {self.role_id}"


class DiscordGuildExemption(models.Model):
    """A Discord username the member policy never removes.

    Matched on the username, and on the account id once the bot has seen
    them, so a rename doesn't drop the exemption.
    """

    guild = models.ForeignKey(
        DiscordGuild,
        on_delete=models.CASCADE,
        related_name="member_exemptions",
    )
    username = models.CharField(max_length=32)
    discord_id = models.BigIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["username"]
        constraints = [
            models.UniqueConstraint(
                fields=["guild", "username"],
                name="discord_guild_exemption_username",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.guild_id} {self.username}"


class DiscordGuildRemoval(models.Model):
    """Someone on a corporation's server who doesn't meet its member policy.

    They are removed, or the CEO is told about them, once flagged_at is
    member_grace_hours old. The row is dropped as soon as they qualify,
    leave, or are exempted.
    """

    REASON_UNLINKED = "unlinked"
    REASON_NOT_CORPORATION = "not_corporation"
    REASON_NOT_ALLIANCE = "not_alliance"
    REASON_CHOICES = [
        (REASON_UNLINKED, "No minmatar.org account"),
        (REASON_NOT_CORPORATION, "Not in the corporation"),
        (REASON_NOT_ALLIANCE, "Not in the alliance"),
    ]

    guild = models.ForeignKey(
        DiscordGuild,
        on_delete=models.CASCADE,
        related_name="member_removals",
    )
    discord_id = models.BigIntegerField()
    username = models.CharField(max_length=32, blank=True, default="")
    display_name = models.CharField(max_length=100, blank=True, default="")
    reason = models.CharField(max_length=16, choices=REASON_CHOICES)
    flagged_at = models.DateTimeField()
    # When the CEO was told about them (the "Tell the CEO" action).
    notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["flagged_at", "discord_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["guild", "discord_id"],
                name="discord_guild_removal_member",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.guild_id} {self.username or self.discord_id}"


class DiscordRoleStrip(models.Model):
    """Someone who left a corporation and still holds roles on its server.

    Pending while stripped_at is empty: their roles are removed once
    flagged_at is member_grace_hours old, and the row is dropped if they
    come back first. After that it is the record of which roles were
    removed, so a director can give them back. A person has at most one
    pending row per server (kept in code: MySQL has no partial unique
    index).
    """

    guild = models.ForeignKey(
        DiscordGuild,
        on_delete=models.CASCADE,
        related_name="role_strips",
    )
    discord_id = models.BigIntegerField()
    username = models.CharField(max_length=32, blank=True, default="")
    display_name = models.CharField(max_length=100, blank=True, default="")
    flagged_at = models.DateTimeField()
    stripped_at = models.DateTimeField(null=True, blank=True)
    # [{"id": "<role id>", "name": "<role name>"}] removed at stripped_at.
    roles = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["flagged_at", "discord_id"]
        indexes = [
            models.Index(
                fields=["guild", "stripped_at"],
                name="discord_role_strip_state",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.guild_id} {self.username or self.discord_id}"


class DiscordChannel(models.Model):
    TEXT = "text"
    VOICE = "voice"
    STAGE = "stage"
    FORUM = "forum"
    CATEGORY = "category"
    UNKNOWN = "unknown"

    CHANNEL_TYPE_CHOICES = [
        (TEXT, "Text"),
        (VOICE, "Voice"),
        (STAGE, "Stage"),
        (FORUM, "Forum"),
        (CATEGORY, "Category"),
        (UNKNOWN, "Unknown"),
    ]

    channel_id = models.BigIntegerField(unique=True)
    guild = models.ForeignKey(
        DiscordGuild,
        on_delete=models.CASCADE,
        related_name="channels",
    )
    name = models.CharField(max_length=255)
    channel_type = models.CharField(
        max_length=32, choices=CHANNEL_TYPE_CHOICES
    )
    track_voice_activity = models.BooleanField(
        default=False,
        help_text=(
            "When enabled, the bot records voice presence in this channel each minute."
        ),
    )
    hide_from_fleets = models.BooleanField(
        default=False,
        db_default=False,
        help_text=(
            "Voice channels only: leave it out of the fleet form's voice "
            "channel list (AFK, Leadership)."
        ),
    )
    # The receive_* switches are copied into forwarding rules on save, which
    # is what posting reads; they go once nothing edits them here (#3556).
    receive_capital_pings = models.BooleanField(
        default=False,
        help_text=(
            "When enabled, capital kills within 8 LY of Amamake are posted here."
        ),
    )
    receive_amarr_fleet_pings = models.BooleanField(
        default=False,
        help_text=(
            "When enabled, Amarr fleet_active feed events are posted here."
        ),
    )
    receive_lp_buyback = models.BooleanField(
        default=False,
        help_text=(
            "When enabled, LP buyback order threads are created in this "
            "forum. Only one channel should have this enabled."
        ),
    )
    receive_buyback = models.BooleanField(
        default=False,
        help_text=(
            "When enabled, hangar buyback purchase-order threads are created "
            "in this forum. Only one channel should have this enabled."
        ),
    )
    receive_lp_conversion_alerts = models.BooleanField(
        default=False,
        db_default=False,
        help_text=(
            "When enabled, the Conversion Team is told here about LP buyback "
            "orders left open for a week. Only one channel should have this "
            "enabled."
        ),
    )
    receive_recruiter_alerts = models.BooleanField(
        default=False,
        db_default=False,
        help_text=(
            "When enabled, recruiters are told here when an applicant has "
            "alliance exit history. Recruiters only: never a channel the "
            "applicant can see. Only one channel should have this enabled."
        ),
    )
    receive_ship_haul_requests = models.BooleanField(
        default=False,
        db_default=False,
        help_text=(
            "When enabled, capital pilots are asked here to carry ships "
            "pilots want moved (the Freight page's Ships tab). Only one "
            "channel should have this enabled."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.receive_lp_buyback:
            type(self).objects.filter(receive_lp_buyback=True).exclude(
                pk=self.pk
            ).update(receive_lp_buyback=False)
        if self.receive_buyback:
            type(self).objects.filter(receive_buyback=True).exclude(
                pk=self.pk
            ).update(receive_buyback=False)
        if self.receive_lp_conversion_alerts:
            type(self).objects.filter(
                receive_lp_conversion_alerts=True
            ).exclude(pk=self.pk).update(receive_lp_conversion_alerts=False)
        if self.receive_recruiter_alerts:
            type(self).objects.filter(receive_recruiter_alerts=True).exclude(
                pk=self.pk
            ).update(receive_recruiter_alerts=False)
        if self.receive_ship_haul_requests:
            type(self).objects.filter(receive_ship_haul_requests=True).exclude(
                pk=self.pk
            ).update(receive_ship_haul_requests=False)

    def __str__(self) -> str:
        return f"{self.name} ({self.get_channel_type_display()})"


class DiscordChannelForwardingRule(models.Model):
    """Posts of one event go to one channel, narrowed by the filters set.

    What the owner may receive is worked out at send time
    (discord.forwarding.matching), never stored here.
    """

    channel = models.ForeignKey(
        DiscordChannel,
        on_delete=models.CASCADE,
        related_name="forwarding_rules",
    )
    event = models.CharField(max_length=32, choices=Event.choices)
    owner = models.CharField(max_length=24, choices=Owner.choices)
    corporation = models.ForeignKey(
        "eveonline.EveCorporation",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="discord_forwarding_rules",
    )
    # The owner of a coordination rule; a filter on any other.
    campaign = models.ForeignKey(
        "campaigns.Campaign",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="discord_forwarding_rules",
    )
    campaign_link = models.ForeignKey(
        "campaigns.CampaignDiscordLink",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="discord_forwarding_rules",
    )
    audience = models.ForeignKey(
        "fleets.EveFleetAudience",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="discord_forwarding_rules",
    )
    tribe_group = models.ForeignKey(
        "tribes.TribeGroup",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="discord_forwarding_rules",
    )
    # Not part of the key: switching it changes the rule.
    own_fleets_only = models.BooleanField(default=False)
    registered_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    last_posted_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=255, blank=True, default="")
    paused_at = models.DateTimeField(null=True, blank=True)
    paused_reason = models.CharField(max_length=255, blank=True, default="")
    # KEY_FIELDS in one string (the event alone when only one channel may
    # have it): MariaDB treats NULLs as distinct, so a
    # unique constraint over the columns wouldn't stop a duplicate. Only
    # save() and register() fill it: don't use bulk_create(), or update() on
    # one of KEY_FIELDS. A data migration computes it itself.
    rule_key = models.CharField(max_length=191, unique=True, editable=False)

    KEY_FIELDS = (
        "channel_id",
        "event",
        "owner",
        "corporation_id",
        "campaign_id",
        "campaign_link_id",
        "audience_id",
        "tribe_group_id",
    )

    def __str__(self) -> str:
        return f"{self.get_event_display()} to {self.channel}"

    def key(self) -> str:
        if self.event in SINGLE_CHANNEL_EVENTS:
            return str(self.event)
        return ":".join(str(getattr(self, name)) for name in self.KEY_FIELDS)

    def clean(self):
        problem = rule_problem(
            event=self.event,
            owner=self.owner,
            corporation_id=self.corporation_id,
            campaign_id=self.campaign_id,
            campaign_link_id=self.campaign_link_id,
            audience_id=self.audience_id,
            tribe_group_id=self.tribe_group_id,
            own_fleets_only=self.own_fleets_only,
        )
        if problem:
            raise ValidationError(problem)

    def save(self, *args, **kwargs):
        self.clean()
        fields = kwargs.get("update_fields")
        key_names = {name.removesuffix("_id") for name in self.KEY_FIELDS}
        if fields is None:
            self.rule_key = self.key()
        elif key_names & {name.removesuffix("_id") for name in fields}:
            # The key and what it is made of are stored together. Any other
            # partial save leaves it alone: this copy may be out of date.
            self.rule_key = self.key()
            kwargs["update_fields"] = {*fields, *self.KEY_FIELDS, "rule_key"}
        super().save(*args, **kwargs)

    @classmethod
    def register(cls, *, registered_by=None, **fields):
        """Create the rule, or update the one that already exists. Without
        ``registered_by`` it keeps whoever set it up."""
        fields = {"own_fleets_only": False, **fields}
        if registered_by is not None:
            fields["registered_by"] = registered_by
        rule, _ = cls.objects.update_or_create(
            rule_key=cls(**fields).key(), defaults=fields
        )
        return rule


class DiscordBoard(models.Model):
    """The one message a channel keeps edited for an event, whoever set
    the rule (the "Stored Discord message" pattern)."""

    channel_id = models.BigIntegerField()
    event = models.CharField(max_length=32, choices=Event.choices)
    message_id = models.BigIntegerField(null=True, blank=True)
    # Hash of the last content sent, so an unchanged board is not edited.
    content_hash = models.CharField(max_length=64, blank=True, default="")
    # Set while one task is posting or editing.
    sending_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["channel_id", "event"],
                name="discord_board_unique",
            )
        ]


class DiscordPingSent(models.Model):
    """A channel a fleet's start ping went to, written before it is queued
    so the channel is never pinged twice."""

    # Not a foreign key: ``discord`` doesn't import ``fleets``.
    fleet_id = models.BigIntegerField()
    channel_id = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["fleet_id", "channel_id"],
                name="discord_ping_sent_unique",
            )
        ]


class DiscordChannelExposure(models.Model):
    """Someone who can read a corporation channel that receives alliance
    fleets and shouldn't (discord.channel_exposure)."""

    guild = models.ForeignKey(
        DiscordGuild, on_delete=models.CASCADE, related_name="exposures"
    )
    channel_id = models.BigIntegerField()
    discord_id = models.BigIntegerField()
    username = models.CharField(max_length=100, blank=True, default="")
    # not_linked or not_alliance.
    reason = models.CharField(max_length=16)
    first_seen_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["channel_id", "discord_id"],
                name="discord_exposure_unique",
            )
        ]
