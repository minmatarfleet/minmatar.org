import logging
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.db import models
from django.utils import timezone

from app.links import fitting_url, fleet_edit_url, voice_url
from discord.outbox import queue_channel_message
from eveonline.client import EsiClient
from eveonline.models import EveCharacter, EveLocation
from eveonline.helpers.characters import user_primary_character
from fittings.models import EveDoctrine, EveFitting, EveFittingRefit
from fittings.variant import DoctrineVariant
from fleets.helpers.member_ships import (
    apply_esi_fleet_member,
    mark_members_left,
)
from fleets.helpers.eft_items import fitting_href
from fleets.motd import get_motd
from fleets.helpers.start_ping import build_start_ping
from fleets.helpers.voice_channels import ping_voice, voice_link
from fleets.helpers.fleet_boss import (
    active_fleet_as_boss,
    find_fleet_boss,
    fleet_boss_alt,
    in_game_fleet_commander,
)

logger = logging.getLogger(__name__)

# ESI rejects fleet MOTDs longer than this (characters).
MOTD_MAX_LENGTH = 4000


# Campaign fleets are tracked like any other fleet but never scheduled, so
# the catalog and the schedule filter them out.
CAMPAIGN_FLEET_TYPES = ("standing", "gang")


class FleetVoiceOption(models.Model):
    """Where a fleet talks: a Discord server, or the alliance Mumble server.

    FCs pick one when scheduling; the fleet MOTD shows it. Managed in the
    admin. An inactive option can't be picked (Mumble starts inactive and is
    switched on at go-live). See docs/mumble-architecture.md.
    """

    KIND_DISCORD = "discord"
    KIND_MUMBLE = "mumble"
    KIND_CHOICES = (
        (KIND_DISCORD, "Discord"),
        (KIND_MUMBLE, "Mumble"),
    )

    name = models.CharField(max_length=64, unique=True)
    kind = models.CharField(
        max_length=16, choices=KIND_CHOICES, default=KIND_DISCORD
    )
    link = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Link shown in the fleet MOTD, e.g. a Discord invite.",
    )
    discord_guild_id = models.BigIntegerField(
        null=True,
        blank=True,
        help_text="The server whose voice channels the fleet form lists.",
    )
    discord_channel_id = models.BigIntegerField(
        null=True,
        blank=True,
        help_text="The voice channel the fleet form starts on.",
    )
    is_default = models.BooleanField(
        default=False, help_text="Picked for new fleets. Keep exactly one."
    )
    is_active = models.BooleanField(
        default=True, help_text="Only active options can be picked."
    )
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("order", "name")

    def __str__(self):
        return str(self.name)

    @property
    def is_mumble(self) -> bool:
        return self.kind == self.KIND_MUMBLE

    @classmethod
    def default_option(cls):
        return (
            cls.objects.filter(is_default=True, is_active=True).first()
            or cls.objects.filter(
                is_active=True, kind=cls.KIND_DISCORD
            ).first()
        )


class EveFleet(models.Model):
    """
    Model for storing a fleet in our database
    """

    fleet_types = (
        ("strategic", "Strategic Operation"),
        ("non_strategic", "Non Strategic Operation"),
        ("training", "Training Operation"),
        ("npsi", "NPSI"),
        # Campaign fleets. Neither appears on the schedule: a standing fleet
        # is always up and a gang is formed on the spot.
        ("standing", "Campaign Standing Fleet"),
        ("gang", "Campaign Gang"),
    )
    description = models.TextField(blank=True)
    objective = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="Short tagline for the fleet (one sentence).",
    )
    type = models.CharField(max_length=32, choices=fleet_types)

    start_time = models.DateTimeField()

    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )

    audience = models.ForeignKey(
        "EveFleetAudience", on_delete=models.SET_NULL, null=True, blank=True
    )
    doctrine = models.ForeignKey(
        EveDoctrine, on_delete=models.SET_NULL, null=True, blank=True
    )
    # Navy or Open, kept from when it was scheduled. Blank: every ship of the
    # doctrine. Read ``variant``. docs/fittings.md, "Navy and Open".
    doctrine_variant = models.CharField(
        max_length=8,
        choices=DoctrineVariant.choices,
        blank=True,
        default="",
        db_default="",
    )
    location = models.ForeignKey(
        EveLocation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        default=None,
    )
    disable_motd = models.BooleanField(null=True, default=False)
    # Pilots see their own sign-ups and the counts; names show only to the
    # fleet's FC and Strategic FCs. On by default.
    hide_volunteers = models.BooleanField(default=True)
    # Record what each member mines while the fleet runs, from the ESI
    # mining ledger. A group fleet takes the group's
    # track_mining_by_default when the create request leaves it out.
    track_mining = models.BooleanField(default=False)

    fleet_statuses = (
        ("pending", "Pending"),
        ("active", "Active"),
        ("complete", "Complete"),
        ("cancelled", "Cancelled"),
        ("unknown", "Unknown"),
    )
    status = models.CharField(
        max_length=32, choices=fleet_statuses, default="unknown"
    )

    # A tribe group fleet: audience is None, the start ping goes to the
    # group's channel and members-only ones are hidden from everyone else.
    # See docs/tribes/tribe-publishing.md.
    host_group = models.ForeignKey(
        "tribes.TribeGroup",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hosted_fleets",
    )
    open_to_alliance = models.BooleanField(
        default=False,
        help_text="Group fleet anyone in the alliance can see and join.",
    )
    on_schedule = models.BooleanField(
        default=False,
        help_text="Open group fleet listed in the #schedule message.",
    )

    campaign = models.ForeignKey(
        "campaigns.Campaign",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fleets",
        help_text="Counts this fleet towards a Faction Warfare campaign.",
    )

    voice_option = models.ForeignKey(
        FleetVoiceOption,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fleets",
        help_text="Where the fleet talks. Empty means the default option.",
    )
    # A Discord option: the voice channel the FC picked on its server
    # (fleets/helpers/voice_channels.py). Empty: the server's invite link.
    voice_channel_id = models.BigIntegerField(null=True, blank=True)
    voice_channel_name = models.CharField(
        max_length=100, blank=True, default="", db_default=""
    )
    # A Mumble option: talk in Fleet 1, open to every community member,
    # instead of a restricted branch (docs/mumble-architecture.md).
    mumble_open = models.BooleanField(default=False, db_default=False)

    # A private fleet: only invited pilots, its FC and Strategic FCs know it
    # exists until it is declassified. See docs/fleets/private-fleets.md.
    invite_only = models.BooleanField(default=False)
    # Scheduled by an allied FC through their campaign FC role, not
    # fleets.create. It has no audience of its own: it pings and is scheduled
    # in its campaign's ally_fleet_audience, read live (effective_audience).
    # Kept out of alliance metrics. docs/campaigns/ally-fleets.md.
    ally_fleet = models.BooleanField(default=False, db_default=False)
    declassified_at = models.DateTimeField(null=True, blank=True)
    # The private coordination thread under the audience's channel.
    discord_thread_id = models.BigIntegerField(null=True, blank=True)
    discord_summary_message_id = models.BigIntegerField(null=True, blank=True)

    # Link to After Action Report in Discord
    # e.g. https://discord.com/channels/1041384161505722368/1398825964225695945
    aar_link = models.CharField(max_length=120, null=True)
    roam_report_url = models.CharField(max_length=255, null=True, blank=True)

    # When the bot asked the fleet to share the fight, so it asks once.
    share_asked_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)
    # When the fleet was cancelled; the fleet board shows a cancelled fleet
    # for a day after this, then drops it. Set and cleared by save().
    cancelled_at = models.DateTimeField(null=True, blank=True)

    DEFAULT_VOICE_LINK = "https://discord.gg/minmatar"
    DEFAULT_VOICE_NAME = "Minmatar Fleet Discord"

    @property
    def effective_audience(self):
        """The audience the fleet pings, is scheduled in and is shown to.

        An allied FC's fleet takes its campaign's ``ally_fleet_audience``
        each time it is read, so a manager's change applies to fleets
        already scheduled; any other fleet has its own.
        """
        if self.ally_fleet:
            campaign = self.campaign
            return campaign.ally_fleet_audience if campaign else None
        return self.audience

    @property
    def effective_voice_option(self):
        """The fleet's voice option, or the default one when none is set."""
        if self.voice_option_id:
            return self.voice_option
        return FleetVoiceOption.default_option()

    @property
    def uses_mumble(self) -> bool:
        option = self.effective_voice_option
        return bool(option and option.is_mumble)

    def motd_voice(self) -> tuple[str, str]:
        """(link, name) for the MOTD's Voice line."""
        option = self.effective_voice_option
        if option is None:
            return self.DEFAULT_VOICE_LINK, self.DEFAULT_VOICE_NAME
        if option.is_mumble:
            link = voice_url()
            host_and_path = link.split("://", 1)[-1]
            return link, f"Mumble — {host_and_path}"
        channel = voice_link(self)
        if channel:
            return channel[1], f"{channel[0]} · {option.name}"
        return option.link or self.DEFAULT_VOICE_LINK, option.name

    @property
    def token(self):
        character = in_game_fleet_commander(self)
        if character and character.token:
            return character.token.valid_access_token()
        else:
            return None

    @property
    def fleet_commander(self):
        return user_primary_character(self.created_by)

    @property
    def fleet_commander_alt(self):
        """The FC's other character running the fleet in game, or None."""
        return fleet_boss_alt(self)

    @property
    def formup_location(self):
        """Get the formup location for the fleet."""
        return self.location

    def __str__(self):
        return f"{self.created_by} - {self.type} - {self.start_time}"

    def save(self, *args, **kwargs):
        """Stamp ``cancelled_at`` when the fleet becomes cancelled.

        A queryset ``update(status=...)`` skips this, and a cancelled fleet
        without ``cancelled_at`` drops off the board at its start time, without
        the day it should get: cancel with ``save()``.
        """
        cancelled = self.status == "cancelled"
        if cancelled != (self.cancelled_at is not None):
            self.cancelled_at = timezone.now() if cancelled else None
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "cancelled_at"}
        super().save(*args, **kwargs)

    def generate_esi_fleet(
        self, character_id: int | None = None
    ) -> "EveFleetInstance":
        """
        Resolve the FC's active fleet from ESI, create or update EveFleetInstance,
        and update in-game fleet (freemove, MOTD). Returns the fleet instance.
        """
        logger.info("Generating ESI fleet for fleet %s", self.id)

        if character_id:
            eve_character = EveCharacter.objects.get(character_id=character_id)
            response = active_fleet_as_boss(eve_character, self.id)
        else:
            # Main first, then whichever other character is boss in game.
            eve_character, response = find_fleet_boss(self.created_by, self.id)

        if EveFleetInstance.objects.filter(id=response["fleet_id"]).exists():
            fleet_instance = EveFleetInstance.objects.get(
                id=response["fleet_id"]
            )
            fleet_instance.eve_fleet = self
            fleet_instance.boss_id = response["fleet_boss_id"]
            fleet_instance.save()
        else:
            fleet_instance = EveFleetInstance.objects.create(
                id=response["fleet_id"],
                boss_id=response["fleet_boss_id"],
                eve_fleet=self,
            )

        fleet_instance.update_eve_fleet(self.disable_motd)
        return fleet_instance

    @property
    def variant(self) -> DoctrineVariant | None:
        """The variant it flies; None when its doctrine has (or had) none."""
        if not (self.doctrine_variant and self.doctrine):
            return None
        if not self.doctrine.navy_variant:
            return None
        return DoctrineVariant(self.doctrine_variant)

    def start_ping(self):
        """The start ping (fleets.helpers.start_ping), or None."""
        return build_start_ping(
            fleet_id=self.id,
            fleet_type_label=self.get_type_display(),
            location_name=(
                self.formup_location.location_name
                if self.formup_location
                else None
            ),
            audience=None if self.host_group_id else self.effective_audience,
            host_group=self.host_group,
            fc_character=self.fleet_commander,
            fc_alt=self.fleet_commander_alt,
            description=self.description,
            objective=self.objective,
            doctrine=self.doctrine,
            variant=self.variant,
            voice=ping_voice(self),
        )

    def notify_discord(self) -> None:
        """
        Send the start ping to a tribe group's own channels, then to every
        channel a forwarding rule picks (the audience's is one).
        """
        if self.invite_only:
            # A private fleet pings its own thread, never the audience.
            # pylint: disable=import-outside-toplevel
            from discord.outbox import on_commit_enqueue
            from fleets.tasks import (
                post_private_fleet_start_ping,
                update_private_fleet_dms,
            )

            on_commit_enqueue(
                post_private_fleet_start_ping,
                (self.id,),
                context=f"fleet {self.id} private start ping",
            )
            # After start() marks the fleet active, so the DMs say started.
            on_commit_enqueue(
                update_private_fleet_dms,
                (self.id,),
                context=f"fleet {self.id} private DMs",
                countdown=30,
            )
            return
        # pylint: disable-next=import-outside-toplevel
        from fleets.helpers.start_ping_router import route_start_ping

        route_start_ping(self, already=self._ping_group_channels())

    def _ping_group_channels(self) -> list[int]:
        """Ping the host group's channels; returns those pinged."""
        if not self.host_group_id:
            return []
        ping = self.start_ping()
        if ping is None or not ping.channel_id:
            return []
        # pylint: disable-next=import-outside-toplevel
        from tribes.helpers.fleet_post_destinations import (
            group_post_destinations,
            send_group_post,
        )

        # The group's role in its channel, @here in each corporation
        # channel that follows the group, when the fleet is open to
        # the alliance (a members-only fleet stays in the group).
        send_group_post(
            self.host_group,
            "start_ping",
            ping.payload,
            f"fleet {self.id} start ping",
            queue=queue_channel_message,
            to_follows=self.open_to_alliance,
        )
        return [
            destination.channel_id
            for destination in group_post_destinations(
                self.host_group,
                "start_ping",
                to_follows=self.open_to_alliance,
            )
        ]

    def activate(self) -> None:
        """Mark the fleet as active and persist."""
        self.status = "active"
        self.save()

    def start(self, character_id: int | None = None) -> None:
        """
        Start the fleet: link to ESI fleet, optionally notify Discord, mark active.
        """
        logger.info("Starting fleet %s", self.id)
        self.generate_esi_fleet(character_id)
        self.notify_discord()
        self.activate()
        if not self.invite_only and self.invites.exists():
            # The invite DMs say the fleet started (a private fleet's are
            # edited from notify_discord).
            # pylint: disable=import-outside-toplevel
            from discord.outbox import on_commit_enqueue
            from fleets.tasks import update_private_fleet_dms

            on_commit_enqueue(
                update_private_fleet_dms,
                (self.id,),
                context=f"fleet {self.id} invite DMs",
            )

    class Meta:
        indexes = [
            models.Index(fields=["start_time"]),
        ]
        permissions = [
            (
                "manage_any_fleet",
                "Can manage any fleet",
            ),
        ]


class EveFleetInstance(models.Model):
    """
    Instance of an EVE Online fleet, tracked by ESI
    """

    id = models.BigIntegerField(primary_key=True)
    eve_fleet = models.ForeignKey(EveFleet, on_delete=models.CASCADE)
    start_time = models.DateTimeField(auto_now_add=True)
    end_time = models.DateTimeField(null=True, blank=True)
    is_free_move = models.BooleanField(default=False)
    is_registered = models.BooleanField(default=False)
    motd = models.TextField(blank=True)
    boss_id = models.IntegerField(null=True)
    last_updated = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    @property
    def active(self):
        return self.end_time is None

    @property
    def has_motd(self) -> bool:
        """True once a MOTD has been pushed to the in-game fleet."""
        return bool(self.motd)

    def update_eve_fleet(self, disable_motd: bool):
        """Update fleet freemove and MOTD"""

        update = {
            "is_free_move": True,
        }

        if not disable_motd:
            self.motd = self.build_motd()
            update["motd"] = self.motd

        response = self.esi_client().update_fleet_details(self.id, update)

        if response.success():
            self.is_free_move = True
            self.save()
        else:
            logger.warning(
                "Error updating Eve fleet %d: %s (%s)",
                self.id,
                response.response,
                response.response_code,
            )

    def refresh_motd(self):
        """Regenerate and push the fleet MOTD to ESI. Public API for callers."""
        return self._update_motd()

    def build_motd(self) -> str:
        """Compose the MOTD text from the fleet's current state (no ESI)."""
        eve_fleet = self.eve_fleet
        formup_location = eve_fleet.formup_location
        kwargs = {
            "role_volunteers": (
                None
                if eve_fleet.hide_volunteers
                else _motd_role_volunteers(eve_fleet)
            ),
            "fleet_edit_url": _motd_fleet_edit_url(eve_fleet),
            "refits": _motd_refits(eve_fleet),
            "composition": _motd_composition(eve_fleet),
            "variant": eve_fleet.variant,
        }
        # In game, the character pilots see (and x up to), never the main.
        fc = in_game_fleet_commander(eve_fleet)
        args = (
            fc.character_id,
            fc.character_name,
            formup_location.location_id if formup_location else None,
            formup_location.short_name if formup_location else None,
            *eve_fleet.motd_voice(),
            eve_fleet.doctrine.doctrine_link if eve_fleet.doctrine else None,
            eve_fleet.doctrine.name if eve_fleet.doctrine else None,
        )
        motd = get_motd(*args, **kwargs)
        # ESI caps the MOTD length; drop the refit section first.
        if len(motd) > MOTD_MAX_LENGTH and kwargs["refits"]:
            kwargs["refits"] = []
            motd = get_motd(*args, **kwargs)
        # In-game DNA links are long; fall back to web links / plain names.
        if len(motd) > MOTD_MAX_LENGTH and kwargs["composition"]:
            kwargs["composition"] = _motd_composition(eve_fleet, in_game=False)
            motd = get_motd(*args, **kwargs)
        return motd

    def _update_motd(self):
        """Update the motd for the fleet and push to ESI."""
        motd = self.build_motd()
        update = {"motd": motd}
        response = self.esi_client().update_fleet_details(self.id, update)
        if not response.success():
            raise ValueError(
                f"Cannot return data for failed ESI call ({response.response_code}): "
                f"{response.response}"
            )
        self.motd = motd
        self.save()
        return response.results() if response.data is not None else None

    def update_is_registered_status(self):
        """
        Fetch the advert status for the fleet
        """
        try:
            # token = self.eve_fleet.token
            # response = esi.client.Fleets.get_fleets_fleet_id(
            #     fleet_id=self.id, token=token
            # ).results()
            response = self.esi_client().get_fleet(self.id).results()

            self.is_registered = response["is_registered"]
            self.save()
            return response
        except Exception as e:
            # Don't need to handle this one gracefully
            logger.warning(
                "ESI call failed getting fleet registered status, %d %s",
                self.eve_fleet.id,
                e,
            )

    def esi_client(self):
        if self.boss_id:
            char_id = self.boss_id
        else:
            char_id = user_primary_character(
                self.eve_fleet.created_by
            ).character_id
        return EsiClient(char_id)

    def update_fleet_members(self):
        """
        Fetch the fleet members for the fleet
        """
        logger.info(
            "Updating members for fleet %d (%s)", self.eve_fleet.id, self.id
        )

        response = self.esi_client().get_fleet_members(self.id)
        if response.success():
            response = response.results()
        else:
            self.handle_fleet_update_esi_failure(response)
            return

        logger.info(
            "Fleet member count %d = %d ", self.eve_fleet.id, len(response)
        )

        ids_to_resolve = set()
        for esi_fleet_member in response:
            ids_to_resolve.add(esi_fleet_member["character_id"])
            ids_to_resolve.add(esi_fleet_member["ship_type_id"])
            ids_to_resolve.add(esi_fleet_member["solar_system_id"])
        ids_to_resolve = list(ids_to_resolve)
        resolved_ids = (
            EsiClient(None).resolve_universe_names(ids_to_resolve).results()
        )
        resolved_ids = {x["id"]: x["name"] for x in resolved_ids}

        for esi_fleet_member in response:
            apply_esi_fleet_member(self, esi_fleet_member, resolved_ids)
        # A live fleet always lists its boss, so an empty answer is a bad
        # read, not everyone leaving at once.
        if response:
            mark_members_left(
                self, {member["character_id"] for member in response}
            )

        self.last_updated = timezone.now()
        self.save()

    def handle_fleet_update_esi_failure(self, esi_response):
        logger.warning(
            "ESI error updating fleet %d: %s (%d)",
            self.eve_fleet.id,
            esi_response.response,
            esi_response.response_code,
        )
        tries = 0
        max_tries = 8
        for member in EveFleetInstanceMember.objects.filter(
            eve_fleet_instance=self
        ):
            # Find an active member who can report who is now boss
            response = EsiClient(member.character_id).get_active_fleet()
            if response.success():
                # Make sure they are in the correct fleet
                if response.data["fleet_id"] == self.id:
                    # Update boss for future ESI calls
                    self.boss_id = response.data["fleet_boss_id"]
                    self.save()
                    logger.info(
                        "Updated fleet boss %d %d",
                        self.eve_fleet.id,
                        self.boss_id,
                    )
                    return
                else:
                    logger.info(
                        "Character no longer in same fleet %d, %d",
                        self.eve_fleet.id,
                        member.character_id,
                    )

            logger.info(
                "Fleet member no longer has access to fleet, char: %d fleet: %d status: %d",
                member.character_id,
                self.eve_fleet.id,
                response.response_code,
            )

            tries += 1
            if tries >= max_tries:
                break

        min_open = self.start_time + timedelta(hours=1)
        if timezone.now() < min_open:
            logger.info(
                "Skipping auto-close for fleet %d: instance open < 1 hour "
                "(boss recovery exhausted after %d tries)",
                self.eve_fleet.id,
                tries,
            )
            return

        logger.info(
            "Closing fleet %d after %d attempts to find new boss",
            self.eve_fleet.id,
            tries,
        )
        self.end_time = timezone.now()
        self.save()

        self.eve_fleet.status = "complete"
        self.eve_fleet.save()
        close_fleet_cleanup(self.eve_fleet)


class EveFleetInstanceMember(models.Model):
    """
    Model for tracking members of a fleet instance
    """

    eve_fleet_instance = models.ForeignKey(
        EveFleetInstance, on_delete=models.CASCADE
    )
    character_id = models.BigIntegerField()
    character_name = models.CharField(max_length=255)

    join_time = models.DateTimeField(auto_now_add=True)
    role = models.CharField(max_length=255)
    role_name = models.CharField(max_length=255)
    ship_type_id = models.BigIntegerField()
    ship_name = models.CharField(max_length=255)
    solar_system_id = models.BigIntegerField()
    solar_system_name = models.CharField(max_length=255)
    squad_id = models.BigIntegerField()
    station_id = models.BigIntegerField(null=True, blank=True)
    takes_fleet_warp = models.BooleanField(default=False)
    wing_id = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)
    # Set by every member poll that lists the pilot.
    last_seen_at = models.DateTimeField(null=True, blank=True)
    # Set when a poll no longer lists the pilot; cleared when they rejoin.
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["character_id"]),
        ]


class EveFleetMiningSegment(models.Model):
    """
    One stint of one member in a fleet that tracks mining.

    Readings are per-ore totals from the pilot's ESI mining ledger, summed
    over every row dated on or after ``since_date`` (any system). The ore
    mined in the stint is ``latest_totals - start_totals``. The live poll and
    the end reading both write ``latest_totals``, so a failed end reading
    still leaves the last good poll. See docs/fleets/mining-tracking.md.
    """

    STATUS_PENDING = "pending"
    STATUS_OPEN = "open"
    STATUS_CLOSING = "closing"
    STATUS_CLOSED = "closed"
    STATUS_CLOSED_STALE = "closed_stale"
    STATUS_NO_SCOPE = "no_scope"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = (
        (STATUS_PENDING, "Waiting for the start reading"),
        (STATUS_OPEN, "Open"),
        (STATUS_CLOSING, "Waiting for the end reading"),
        (STATUS_CLOSED, "Closed"),
        (STATUS_CLOSED_STALE, "Closed on the last poll"),
        (STATUS_NO_SCOPE, "No mining scope"),
        (STATUS_FAILED, "No start reading"),
    )
    ACTIVE_STATUSES = (STATUS_PENDING, STATUS_OPEN, STATUS_CLOSING)

    member = models.ForeignKey(
        EveFleetInstanceMember,
        on_delete=models.CASCADE,
        related_name="mining_segments",
    )
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    # Ledger rows dated on or after this day (EVE time) are summed.
    since_date = models.DateField()
    # {str(type_id): quantity}
    start_totals = models.JSONField(null=True, blank=True)
    latest_totals = models.JSONField(null=True, blank=True)
    start_read_at = models.DateTimeField(null=True, blank=True)
    latest_read_at = models.DateTimeField(null=True, blank=True)
    # ISO times of every ledger read ESI answered while the stint was open
    # or closing, from any caller (the character-sync scheduler included),
    # with or without new ore. The timeline spreads each "+X ore" row over
    # the gap since the read before it.
    read_times = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return (
            f"Mining segment {self.pk} ({self.status}) member {self.member_id}"
        )


class EveFleetInstanceMemberImplantSnapshot(models.Model):
    """Append-only record of a fleet member's active implants at poll time."""

    member = models.ForeignKey(
        EveFleetInstanceMember,
        on_delete=models.CASCADE,
        related_name="implant_snapshots",
    )
    implants = models.JSONField(default=dict, blank=True)
    estimated_value_isk = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["member", "created_at"]),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"{self.member.character_name} @ {self.created_at:%Y-%m-%d %H:%M}"
        )


class EveFleetInstanceMemberShipSnapshot(models.Model):
    """Append-only record of a fleet member's ship at each observed change."""

    member = models.ForeignKey(
        EveFleetInstanceMember,
        on_delete=models.CASCADE,
        related_name="ship_snapshots",
    )
    ship_type_id = models.BigIntegerField()
    ship_name = models.CharField(max_length=255)
    solar_system_id = models.BigIntegerField()
    solar_system_name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["member", "created_at"]),
            models.Index(fields=["member", "ship_type_id"]),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"{self.member.character_name} — {self.ship_name} "
            f"@ {self.created_at:%Y-%m-%d %H:%M}"
        )


class EveFleetFightTimeline(models.Model):
    """A fleet's killmails cut into rounds, rewritten by every rebuild.

    ``killmails`` keeps the matched mails (names, ships, ISK, who was on
    them), so the timeline outlives the feed's 30-day killmail purge and an
    FC edit can re-cut the rounds without matching again. ``payload`` is the
    cut result the API serves. See fleets.helpers.fights.

    ``battle_killmails`` is the round battle report's snapshot: every feed
    killmail in the matched mails' systems from the first matched mail minus
    a minute to the last plus a minute, third parties included, as compact
    rows (see fleets.helpers.fights.battle). ``battle_names`` holds the
    character, corporation, alliance and ship names on them.
    ``battle_collected_at`` is None until a rebuild (or the first report
    request, for older timelines) has taken that snapshot.
    """

    eve_fleet = models.OneToOneField(
        EveFleet, on_delete=models.CASCADE, related_name="fight_timeline"
    )
    killmails = models.JSONField(default=list, blank=True)
    events = models.JSONField(default=list, blank=True)
    names = models.JSONField(default=dict, blank=True)
    payload = models.JSONField(default=dict, blank=True)
    battle_links = models.JSONField(default=dict, blank=True)
    battle_killmails = models.JSONField(default=list, blank=True)
    battle_names = models.JSONField(default=dict, blank=True)
    battle_collected_at = models.DateTimeField(null=True, blank=True)
    computed_at = models.DateTimeField(null=True, blank=True)
    swept_at = models.DateTimeField(null=True, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Fight timeline for fleet {self.eve_fleet_id}"


class EveFleetFightEdit(models.Model):
    """An FC's change to where rounds start and end.

    Edits are points in time, not round numbers, so they still hold when a
    late killmail lands. A merge removes the automatic cuts between ``start``
    and ``end``; a split adds a cut at ``start``.
    """

    class Kind(models.TextChoices):
        MERGE = "merge", "Merge"
        SPLIT = "split", "Split"

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="fight_edits"
    )
    kind = models.CharField(max_length=8, choices=Kind.choices)
    start = models.DateTimeField()
    end = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.kind} on fleet {self.eve_fleet_id} at {self.start}"


class EveFleetBattleSegment(models.Model):
    """A window of a fleet's battle report the FC saved under a name.

    Like fight edits, a segment is a time range, not a round number, so it
    still holds when late killmails or an edit re-cut the rounds.
    """

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="battle_segments"
    )
    name = models.CharField(max_length=64)
    start = models.DateTimeField()
    end = models.DateTimeField()
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start", "id"]

    def __str__(self):
        return f"{self.name} on fleet {self.eve_fleet_id}"


class EveFleetAar(models.Model):
    """The FC's after action report, written on the site.

    A draft until ``posted_at`` is set; then everyone who can see the fleet
    reads it, and the bot keeps its #aars thread the same
    (fleets.helpers.aar_post). See docs/fleets/after-action-reports.md.
    """

    class DiscordState(models.TextChoices):
        OK = "", "Follows the report"
        # Discord refused, or may have made the thread without saying so:
        # nothing is sent again until someone saves the report.
        FAILED = "failed", "Not posted"
        # The thread was deleted in Discord: it isn't posted again.
        GONE = "gone", "Deleted in Discord"
        # Published while the alliance couldn't see the fleet. Opening the
        # fleet later posts nothing until someone saves the report.
        SITE = "site", "Only on the site"

    eve_fleet = models.OneToOneField(
        EveFleet, on_delete=models.CASCADE, related_name="aar"
    )
    title = models.CharField(max_length=100, blank=True)
    prologue = models.TextField(blank=True)
    # [{"at": iso or "", "time": "19:22", "label": str, "text": str}]; "at"
    # is the engagement's start, for the moments the site filled in. None
    # until the FC saves once.
    moments = models.JSONField(null=True, blank=True)
    went_well = models.JSONField(default=list, blank=True)
    next_time = models.JSONField(default=list, blank=True)
    closing = models.TextField(blank=True)

    battle_report = models.ForeignKey(
        "battlereports.BattleReport",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # What the battle report's fights add up to, for the page and the post:
    # {"systems", "groups", "ships_destroyed", "isk_destroyed", ...}.
    battle_summary = models.JSONField(default=dict, blank=True)

    updated_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    # The open editor (a random id the page makes) that saved last, so a
    # second one can't overwrite words it never showed.
    saved_in = models.CharField(max_length=40, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    posted_at = models.DateTimeField(null=True, blank=True)

    # The #aars thread: its id is also its first message's.
    thread_id = models.BigIntegerField(null=True, blank=True)
    message_ids = models.JSONField(default=list, blank=True)
    sending_at = models.DateTimeField(null=True, blank=True)
    discord_state = models.CharField(
        max_length=8,
        choices=DiscordState.choices,
        default=DiscordState.OK,
        blank=True,
    )

    def __str__(self):
        return f"AAR of fleet {self.eve_fleet_id}"


class EveFleetAarImage(models.Model):
    """A screenshot on an AAR, in the private bucket. Only attached ones
    show; the rest are swept with the bucket's other orphans."""

    aar = models.ForeignKey(
        EveFleetAar, on_delete=models.CASCADE, related_name="images"
    )
    object_key = models.CharField(max_length=200)
    size_bytes = models.PositiveIntegerField()
    attached = models.BooleanField(default=False)
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"Screenshot {self.pk} on AAR {self.aar_id}"


class EveFleetMedia(models.Model):
    """A YouTube video or a screenshot a pilot shared from a fleet.

    Everyone who can see the fleet sees it, and nobody approves it. A
    screenshot shows once it is ``attached``; one never attached is swept
    with the bucket's other orphans. See docs/fleets/share-the-fight.md.
    """

    class Kind(models.TextChoices):
        VIDEO = "video", "Video"
        SCREENSHOT = "screenshot", "Screenshot"

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="media"
    )
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="fleet_media"
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    # A video: its id on YouTube, and its title when it was shared.
    video_id = models.CharField(max_length=11, blank=True, default="")
    title = models.CharField(max_length=200, blank=True, default="")
    # A screenshot: a JPEG in the private bucket.
    object_key = models.CharField(max_length=200, blank=True, default="")
    size_bytes = models.PositiveIntegerField(default=0)
    attached = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["eve_fleet", "video_id"],
                condition=~models.Q(video_id=""),
                name="fleet_media_video_once",
            ),
        ]

    def __str__(self):
        return f"{self.kind} {self.pk} of fleet {self.eve_fleet_id}"


class EveFleetMediaRequest(models.Model):
    """A pilot asked to be muted in, or removed from, a shared video."""

    media = models.ForeignKey(
        EveFleetMedia, on_delete=models.CASCADE, related_name="requests"
    )
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="fleet_media_requests"
    )
    note = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["media", "user"], name="fleet_media_request_once"
            ),
        ]

    def __str__(self):
        return f"{self.user} asked about media {self.media_id}"


class EveFleetScoutRequest(models.Model):
    """A location or an alliance the FC asked Recon to watch for a fleet.

    One scout holds it at a time; ``fleets.helpers.scouting`` has the rules.
    """

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="scout_requests"
    )
    # Exactly one of the two is set.
    solar_system_id = models.BigIntegerField(null=True, blank=True)
    alliance_id = models.BigIntegerField(null=True, blank=True)
    # Count the alliance's capital pilots, not everyone: a request of its own.
    count_capitals = models.BooleanField(default=False, db_default=False)
    # The system's or the alliance's.
    name = models.CharField(max_length=255)
    # Why this system, shown only to pilots who may see it.
    timer = models.ForeignKey(
        "structures.EveStructureTimer",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    structure = models.ForeignKey(
        "structures.EveStructure",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    taken_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scout_requests_taken",
    )
    # When it was taken or last reported on.
    active_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["eve_fleet", "solar_system_id"],
                name="fleet_scout_system_once",
            ),
            models.UniqueConstraint(
                fields=["eve_fleet", "alliance_id", "count_capitals"],
                name="fleet_scout_group_once",
            ),
        ]

    def __str__(self):
        return f"Scouting {self.title} for fleet {self.eve_fleet_id}"

    @property
    def title(self) -> str:
        """Its name where the two requests for one alliance stand together."""
        return f"Capitals, {self.name}" if self.count_capitals else self.name


class EveFleetScoutReport(models.Model):
    """What a scout saw: one Local list, counted when it was sent."""

    request = models.ForeignKey(
        EveFleetScoutRequest, on_delete=models.CASCADE, related_name="reports"
    )
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scout_reports",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # Empty when a watched alliance was nowhere to be seen.
    solar_system_id = models.BigIntegerField(null=True, blank=True)
    system_name = models.CharField(max_length=255, blank=True, default="")
    note = models.CharField(max_length=500, blank=True, default="")
    pilots = models.PositiveIntegerField(default=0)
    # False when ESI couldn't say who they are: only ``pilots`` counts then.
    resolved = models.BooleanField(default=True)
    hostile = models.PositiveIntegerField(default=0)
    neutral = models.PositiveIntegerField(default=0)
    friendly = models.PositiveIntegerField(default=0)
    # The hostile groups, biggest first: [{kind, id, name, count}].
    groups = models.JSONField(default=list, blank=True)
    # Pilots of every alliance seen: {alliance id: count}.
    alliances = models.JSONField(default=dict, blank=True)
    # Every pilot: [{id, name, group, standing}]. Large, so lists defer it.
    characters = models.JSONField(default=list, blank=True)
    # Where capitals were asked for, the alliance's capital pilots seen:
    # [{id, name, group, hulls}], and how many it had active that day.
    capitals = models.JSONField(null=True, blank=True)
    capitals_active = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"Report {self.pk} on request {self.request_id}"


class EveFleetScoutPost(models.Model):
    """The one post in Recon's channel for a fleet's scouting requests, and
    which reminders were dealt with (``fleets.helpers.scouting_post``)."""

    eve_fleet = models.OneToOneField(
        EveFleet, on_delete=models.CASCADE, related_name="scout_post"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # Both empty while nothing is posted.
    channel_id = models.BigIntegerField(null=True, blank=True)
    message_id = models.BigIntegerField(null=True, blank=True)
    # What the message shows, so it is only edited when that changes.
    content_hash = models.CharField(max_length=64, blank=True, default="")
    # A worker is sending since then.
    sending_at = models.DateTimeField(null=True, blank=True)
    # Discord refused it, or a send may or may not have arrived: left alone
    # until the next ask or reminder.
    failed = models.BooleanField(default=False)
    # The fleet is over and the post says so.
    closed = models.BooleanField(default=False, db_index=True)
    # A ping waits to be sent: the FC's, or a reminder's.
    ping_due_at = models.DateTimeField(null=True, blank=True)
    ping_reminds = models.BooleanField(default=False)
    pinged_at = models.DateTimeField(null=True, blank=True)
    # The form-up time each reminder was dealt with for. A fleet that moves
    # gets them again.
    day_reminded_for = models.DateTimeField(null=True, blank=True)
    hours_reminded_for = models.DateTimeField(null=True, blank=True)
    scouts_reminded_for = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Scouting post of fleet {self.eve_fleet_id}"


class EveFleetInstanceMemberRole(models.Model):
    """
    Optional role assigned to a fleet instance member for critical fleet positions.
    Roles: Logi FC, Links, Cyno, Scout.
    For roles that need extra coordination (e.g. Links), use the optional RoleDetail.
    """

    ROLE_LOGI_ANCHOR = "logi_anchor"
    ROLE_LINKS = "links"
    ROLE_CYNO = "cyno"
    ROLE_SCOUT = "scout"

    ROLE_CHOICES = (
        (ROLE_LOGI_ANCHOR, "Logi FC"),
        (ROLE_LINKS, "Links"),
        (ROLE_CYNO, "Cyno"),
        (ROLE_SCOUT, "Scout"),
    )

    eve_fleet_instance_member = models.ForeignKey(
        EveFleetInstanceMember,
        on_delete=models.CASCADE,
        related_name="filled_roles",
    )
    role = models.CharField(max_length=32, choices=ROLE_CHOICES)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["eve_fleet_instance_member", "role"],
                name="fleets_member_role_unique",
            )
        ]
        indexes = [
            models.Index(fields=["eve_fleet_instance_member", "role"]),
        ]

    def __str__(self):
        parts = [
            self.eve_fleet_instance_member.character_name,
            self.get_role_display(),
        ]
        try:
            detail = self.detail
            if detail.subtype:
                parts.append(f"({detail.get_subtype_display()})")
            if detail.quantity is not None:
                parts.append(f"×{detail.quantity}")
        except EveFleetInstanceMemberRoleDetail.DoesNotExist:
            pass
        return " — ".join(parts)


class EveFleetInstanceMemberRoleDetail(models.Model):
    """
    Optional detail for a fleet member role when the role needs extra coordination
    (e.g. Links: subtype ehp/info/skirmish; quantity for slot counts).
    """

    SUBTYPE_EHP = "ehp"
    SUBTYPE_INFO = "info"
    SUBTYPE_SKIRMISH = "skirmish"

    SUBTYPE_CHOICES = (
        (SUBTYPE_EHP, "EHP"),
        (SUBTYPE_INFO, "Info"),
        (SUBTYPE_SKIRMISH, "Skirmish"),
    )

    eve_fleet_instance_member_role = models.OneToOneField(
        EveFleetInstanceMemberRole,
        on_delete=models.CASCADE,
        related_name="detail",
    )
    subtype = models.CharField(
        max_length=16,
        choices=SUBTYPE_CHOICES,
        null=True,
        blank=True,
        help_text="Optional; e.g. ehp, info, skirmish for roles that need it.",
    )
    quantity = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="Optional; for roles that need a count (e.g. link slots).",
    )

    def __str__(self):
        parts = [str(self.eve_fleet_instance_member_role)]
        if self.subtype:
            parts.append(self.get_subtype_display())
        if self.quantity is not None:
            parts.append(f"×{self.quantity}")
        return " — ".join(parts)


class EveFleetRoleVolunteer(models.Model):
    """
    User volunteers a character for a fleet role (upcoming fleet).
    Same role choices as EveFleetInstanceMemberRole; optional subtype/quantity for coordination.
    """

    ROLE_LOGI_ANCHOR = "logi_anchor"
    ROLE_LINKS = "links"
    ROLE_CYNO = "cyno"
    ROLE_SCOUT = "scout"

    ROLE_CHOICES = (
        (ROLE_LOGI_ANCHOR, "Logi FC"),
        (ROLE_LINKS, "Links"),
        (ROLE_CYNO, "Cyno"),
        (ROLE_SCOUT, "Scout"),
    )

    SUBTYPE_EHP = "ehp"
    SUBTYPE_INFO = "info"
    SUBTYPE_SKIRMISH = "skirmish"

    SUBTYPE_CHOICES = (
        (SUBTYPE_EHP, "EHP"),
        (SUBTYPE_INFO, "Info"),
        (SUBTYPE_SKIRMISH, "Skirmish"),
    )

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="role_volunteers"
    )
    character_id = models.BigIntegerField()
    character_name = models.CharField(max_length=255)
    role = models.CharField(max_length=32, choices=ROLE_CHOICES)
    subtype = models.CharField(
        max_length=16,
        choices=SUBTYPE_CHOICES,
        null=True,
        blank=True,
    )
    quantity = models.PositiveSmallIntegerField(null=True, blank=True)
    # FC-assigned system for cyno volunteers. Private: never shown in the
    # MOTD; only the FC and the volunteer see it, and the pilot gets a DM.
    solar_system_id = models.BigIntegerField(null=True, blank=True)
    solar_system_name = models.CharField(
        max_length=255, blank=True, default=""
    )

    class Meta:
        """Unique per fleet/character/role; default ordering for display."""

        constraints = [
            models.UniqueConstraint(
                fields=["eve_fleet", "character_id", "role"],
                name="fleets_role_volunteer_unique",
            )
        ]
        indexes = [
            models.Index(fields=["eve_fleet"]),
        ]
        ordering = ["eve_fleet", "role", "id"]

    def __str__(self):
        return f"{self.character_name} — {self.get_role_display()}"


class EveFleetFitting(models.Model):
    """
    One ship in a fleet's ad-hoc composition. Lets an FC build a "makeshift
    doctrine" from catalog fittings (``fitting`` set) or run something
    completely different by pasting EFT (``eft_format`` set, ``fitting``
    null). Merged with the doctrine's fittings when the fleet has one.
    """

    ROLE_CHOICES = (
        ("primary", "Primary"),
        ("secondary", "Academy"),
        ("support", "Support"),
        ("utility", "Utility"),
        ("alts", "Alts"),
        ("capitals", "Capitals"),
    )

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="fleet_fittings"
    )
    fitting = models.ForeignKey(
        EveFitting,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="fleet_fittings",
        help_text="Catalog fitting; leave empty for a manual EFT fit.",
    )
    name = models.CharField(max_length=255)
    ship_id = models.IntegerField()
    eft_format = models.TextField(
        blank=True,
        default="",
        help_text="EFT block for manual fits (ignored for catalog fits).",
    )
    role = models.CharField(
        max_length=16, choices=ROLE_CHOICES, default="primary"
    )
    order = models.PositiveSmallIntegerField(default=0)
    # In-game saved fitting created under the FC for manual fits, removed
    # when the fleet closes (see fleets.helpers.esi_fittings).
    esi_fitting_id = models.BigIntegerField(null=True, blank=True)
    esi_character_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        # A catalog fit may appear once per fleet; enforced in the create
        # endpoint because MariaDB ignores conditional unique constraints.
        indexes = [
            models.Index(fields=["eve_fleet"]),
        ]
        ordering = ["eve_fleet", "order", "id"]

    @property
    def is_manual(self) -> bool:
        return self.fitting_id is None

    @property
    def effective_eft(self) -> str:
        if self.fitting_id:
            return self.fitting.eft_format
        return self.eft_format

    def __str__(self):
        return f"{self.eve_fleet_id} — {self.name}"


class EveFleetShipVolunteer(models.Model):
    """
    User volunteers a character to fly one of the fittings in the fleet's
    composition (doctrine or fleet fitting) for an upcoming fleet.
    Exactly one of ``fitting`` / ``fleet_fitting`` is set.
    """

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="ship_volunteers"
    )
    character_id = models.BigIntegerField()
    character_name = models.CharField(max_length=255)
    fitting = models.ForeignKey(
        EveFitting,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="fleet_ship_volunteers",
    )
    fleet_fitting = models.ForeignKey(
        EveFleetFitting,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="ship_volunteers",
    )
    # Command bursts this pilot will run online, by kind ("skirmish",
    # "information", ...). Defaults to the fit's online bursts; the pilot can
    # switch to any fitted ones (see fleets.helpers.fit_roles).
    bursts = models.JSONField(default=list, blank=True)
    # A hull outside the composition: the pilot brings this ship instead of
    # one of the FC's fits. Set instead of ``fitting`` / ``fleet_fitting``.
    ship_type_id = models.BigIntegerField(null=True, blank=True)
    ship_name = models.CharField(max_length=255, blank=True, default="")
    # FC-assigned cyno system for a cyno fit. Private: shown only to the FC
    # and the pilot, DM'd on Discord, never in the MOTD.
    solar_system_id = models.BigIntegerField(null=True, blank=True)
    solar_system_name = models.CharField(
        max_length=255, blank=True, default=""
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["eve_fleet", "character_id", "fitting"],
                name="fleets_ship_volunteer_unique",
            ),
            models.UniqueConstraint(
                fields=["eve_fleet", "character_id", "fleet_fitting"],
                name="fleets_ship_volunteer_fleet_fitting_unique",
            ),
            models.UniqueConstraint(
                fields=["eve_fleet", "character_id", "ship_type_id"],
                name="fleets_ship_volunteer_hull_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        fitting__isnull=False,
                        fleet_fitting__isnull=True,
                        ship_type_id__isnull=True,
                    )
                    | models.Q(
                        fitting__isnull=True,
                        fleet_fitting__isnull=False,
                        ship_type_id__isnull=True,
                    )
                    | models.Q(
                        fitting__isnull=True,
                        fleet_fitting__isnull=True,
                        ship_type_id__isnull=False,
                    )
                ),
                name="fleets_ship_volunteer_one_target",
            ),
        ]
        indexes = [
            models.Index(fields=["eve_fleet"]),
        ]
        ordering = ["eve_fleet", "fitting", "fleet_fitting", "id"]

    @property
    def is_off_doctrine(self) -> bool:
        return bool(self.ship_type_id)

    @property
    def target_key(self) -> str:
        """Matches ``CompositionEntry.key``; ``s:<type id>`` for a hull."""
        if self.fitting_id:
            return f"f:{self.fitting_id}"
        if self.fleet_fitting_id:
            return f"m:{self.fleet_fitting_id}"
        return f"s:{self.ship_type_id}"

    @property
    def target_name(self) -> str:
        if self.fitting_id:
            return self.fitting.name
        if self.fleet_fitting_id:
            return self.fleet_fitting.name
        return self.ship_name

    @property
    def target_ship_id(self) -> int:
        if self.fitting_id:
            return self.fitting.ship_id
        if self.fleet_fitting_id:
            return self.fleet_fitting.ship_id
        return self.ship_type_id

    @property
    def target_eft(self) -> str:
        if self.fitting_id:
            return self.fitting.eft_format
        if self.fleet_fitting_id:
            return self.fleet_fitting.effective_eft
        # No fit: the hull alone, so callers that read the EFT header still
        # find the ship.
        return (
            f"[{self.ship_name}, {self.ship_name}]" if self.ship_name else ""
        )

    def __str__(self):
        return f"{self.character_name} — {self.target_name}"


class EveFleetComing(models.Model):
    """
    A pilot who said they're coming before the fleet had ships to pick.
    Goes when they pick a ship or can't make it (fleets.helpers.coming).
    """

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="coming"
    )
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="fleets_coming"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["eve_fleet", "user"], name="fleets_coming_unique"
            ),
        ]

    def __str__(self):
        return f"{self.user} coming to fleet {self.eve_fleet_id}"


class EveFleetFittingRefit(models.Model):
    """
    FC-configured refit for one of the fleet's doctrine fittings: what pilots
    should carry in their cargohold so the fit can be swapped in-fleet.
    Optionally points at a curated EveFittingRefit; cargo_modules is the
    editable list of modules to bring (one per line, ``Name xN``).
    """

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="refits"
    )
    fitting = models.ForeignKey(
        EveFitting,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="fleet_refits",
    )
    fleet_fitting = models.ForeignKey(
        EveFleetFitting,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="refits",
    )
    refit = models.ForeignKey(
        EveFittingRefit,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fleet_refits",
    )
    name = models.CharField(max_length=255)
    cargo_modules = models.TextField(
        blank=True,
        default="",
        help_text="Modules to carry in cargo, one per line (``Name xN``).",
    )
    notes = models.CharField(max_length=200, blank=True, default="")
    eft_format = models.TextField(
        blank=True,
        default="",
        help_text="Full EFT of the refitted ship (for in-game links).",
    )
    esi_fitting_id = models.BigIntegerField(null=True, blank=True)
    esi_character_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["eve_fleet", "fitting", "name"],
                name="fleets_refit_unique",
            ),
            models.UniqueConstraint(
                fields=["eve_fleet", "fleet_fitting", "name"],
                name="fleets_refit_fleet_fitting_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(fitting__isnull=False, fleet_fitting__isnull=True)
                    | models.Q(
                        fitting__isnull=True, fleet_fitting__isnull=False
                    )
                ),
                name="fleets_refit_one_target",
            ),
        ]
        indexes = [
            models.Index(fields=["eve_fleet"]),
        ]
        ordering = ["eve_fleet", "fitting", "fleet_fitting", "id"]

    @property
    def target_name(self) -> str:
        return (
            self.fitting.name if self.fitting_id else self.fleet_fitting.name
        )

    @property
    def target_ship_id(self) -> int:
        return (
            self.fitting.ship_id
            if self.fitting_id
            else self.fleet_fitting.ship_id
        )

    @property
    def base_eft(self) -> str:
        return (
            self.fitting.eft_format
            if self.fitting_id
            else self.fleet_fitting.effective_eft
        )

    def __str__(self):
        return f"{self.target_name} → {self.name}"


def _motd_role_volunteers(eve_fleet):
    """
    Build role_volunteers list for get_motd: Logi FC, Cynos.
    Logi FC is a sign-up; cynos are the pilots in (or volunteered for) a
    cyno fit. The FC-assigned cyno system is intentionally NOT included: it
    is private and delivered to the pilot by Discord DM.
    """
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.role_coverage import fleet_role_pilots

    logi_fc = EveFleetRoleVolunteer.objects.filter(
        eve_fleet=eve_fleet, role=EveFleetRoleVolunteer.ROLE_LOGI_ANCHOR
    ).order_by("id")
    cynos = [p for p in fleet_role_pilots(eve_fleet) if p.roles.cyno]
    return [
        ("Logi FC", [(v.character_id, v.character_name) for v in logi_fc]),
        ("Cynos", [(p.character_id, p.character_name) for p in cynos]),
    ]


def close_fleet_cleanup(eve_fleet) -> None:
    """Housekeeping when a fleet ends: drop the in-game fittings we saved."""
    if eve_fleet.invite_only:
        # pylint: disable=import-outside-toplevel
        from discord.outbox import on_commit_enqueue
        from fleets.tasks import close_private_fleet_thread

        on_commit_enqueue(
            close_private_fleet_thread,
            (eve_fleet.id,),
            context=f"fleet {eve_fleet.id} close thread",
        )
    if eve_fleet.uses_mumble:
        # pylint: disable=import-outside-toplevel
        from voice.leases import schedule_release

        schedule_release(eve_fleet)
    # pylint: disable-next=import-outside-toplevel
    from fleets.helpers.media_ask import queue_ask

    queue_ask(eve_fleet)
    from fleets.helpers.esi_fittings import (  # pylint: disable=import-outside-toplevel
        cleanup_fleet_esi_fittings,
    )

    try:
        cleanup_fleet_esi_fittings(eve_fleet)
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.warning(
            "ESI fitting cleanup failed for fleet %s: %s", eve_fleet.id, e
        )
    close_fleet_mining(eve_fleet)


def close_fleet_mining(eve_fleet) -> None:
    """End every open mining stint; end readings follow after the lag."""
    # pylint: disable=import-outside-toplevel
    from fleets.helpers.mining import close_open_segments

    try:
        close_open_segments(eve_fleet)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.exception(
            "Closing mining stints failed for fleet %s", eve_fleet.id
        )


def _motd_refits(eve_fleet):
    """
    Build refits list for get_motd: [(refit_name, refit_href)].
    refit_href is an in-game ``fitting:`` link when the refit EFT resolves.
    """
    refits = EveFleetFittingRefit.objects.filter(eve_fleet=eve_fleet)
    return [
        (
            refit.name,
            fitting_href(refit.eft_format) if refit.eft_format else None,
        )
        for refit in refits
    ]


def _fitting_web_url(fitting_id):
    """Public fitting page for a catalog fit; None for manual fits."""
    if not fitting_id:
        return None
    return fitting_url(fitting_id)


def _motd_composition(eve_fleet, in_game=True):
    """
    Fleet-specific fits for the MOTD when there is no doctrine: list of
    (name, href|None). Every fit opens in-game via a ``fitting:`` DNA link;
    catalog fits fall back to their web page when the hull is unknown or
    when ``in_game`` is off (MOTD too long).
    """
    if eve_fleet.doctrine_id:
        return []
    fittings = EveFleetFitting.objects.filter(eve_fleet=eve_fleet).order_by(
        "role", "order", "id"
    )
    return [
        (
            f.name,
            (fitting_href(f.effective_eft) if in_game else None)
            or _fitting_web_url(f.fitting_id),
        )
        for f in fittings
    ]


def _motd_fleet_edit_url(eve_fleet):
    """URL to the fleet edit page for MOTD."""
    return fleet_edit_url(eve_fleet.id)


class EveFleetAudience(models.Model):
    """
    Used to scope fleets to a specific audience
    """

    name = models.CharField(max_length=255)
    groups = models.ManyToManyField(Group, blank=True)
    # The ping channel's name as pilots read it. The channel itself is a
    # forwarding rule, made in Django admin.
    discord_channel_name = models.CharField(
        max_length=255, null=True, blank=True
    )
    image_url = models.URLField(
        max_length=500,
        null=True,
        blank=True,
        help_text="URL to the image to display for this fleet audience",
    )
    add_to_schedule = models.BooleanField(default=True)
    hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return str(self.name)

    @property
    def discord_channel_id(self) -> int | None:
        """The channel its fleets ping (``fleets.helpers.audience_rules``)."""
        # pylint: disable-next=import-outside-toplevel
        from fleets.helpers.audience_rules import ping_channel_id

        return ping_channel_id(self)


class NpsiEventSource(models.Model):
    """External NPSI calendar feed (e.g. Unaligned iCal JSON)."""

    name = models.CharField(max_length=100, unique=True)
    feed_url = models.URLField(max_length=500)
    fc_character_name = models.CharField(
        max_length=255,
        help_text="Fallback FC if the feed item has no character_name.",
    )
    default_audience = models.ForeignKey(
        EveFleetAudience,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="Required before events can be posted to the schedule.",
    )
    default_type = models.CharField(
        max_length=32,
        choices=EveFleet.fleet_types,
        default="npsi",
    )
    default_location = models.ForeignKey(
        EveLocation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    enabled = models.BooleanField(default=True)
    # Set by every poll: when it last ran, whether it read the feed, and why
    # not.
    last_polled_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "NPSI event source"

    def __str__(self):
        return str(self.name)


class NpsiExternalEvent(models.Model):
    """One calendar occurrence from an NPSI feed."""

    class Status(models.TextChoices):
        SEEN = "seen", "Seen"
        NOTIFIED = "notified", "Notified"
        CREATED = "created", "Posted"
        SKIPPED = "skipped", "Skipped"

    source = models.ForeignKey(
        NpsiEventSource,
        on_delete=models.CASCADE,
        related_name="events",
    )
    fingerprint = models.CharField(max_length=64, unique=True, db_index=True)
    summary = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    location_text = models.CharField(max_length=255, blank=True)
    character_name = models.CharField(max_length=255, blank=True)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField(null=True, blank=True)
    all_day = models.BooleanField(default=False)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.SEEN,
    )
    skip_reason = models.CharField(max_length=255, blank=True)
    eve_fleet = models.ForeignKey(
        EveFleet,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    discord_channel_id = models.BigIntegerField(null=True, blank=True)
    discord_message_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "NPSI external event"
        ordering = ["start_time"]

    def __str__(self):
        return f"{self.summary} @ {self.start_time}"


class EveFleetInviteWave(models.Model):
    """One send of fleet invites: a bulk send or a single pilot. The FC
    never sees waves; they keep what was picked, the note and the pacing."""

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="invite_waves"
    )
    number = models.PositiveSmallIntegerField()
    sent_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    note = models.CharField(max_length=300, blank=True, default="")
    # What the FC picked, kept so the Invites tab can label the wave.
    tribe_group_ids = models.JSONField(default=list, blank=True)
    corporation_ids = models.JSONField(default=list, blank=True)
    user_ids = models.JSONField(default=list, blank=True)
    # Alliance health onboarding buckets: "first_week", "more_fleets".
    onboarding = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # Set when the paced sender has sent every DM in the wave.
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["eve_fleet", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["eve_fleet", "number"],
                name="fleets_invite_wave_unique_number",
            )
        ]

    def __str__(self):
        return f"{self.eve_fleet_id} wave {self.number}"


class EveFleetInvite(models.Model):
    """A player invited to a fleet, and their answer."""

    ANSWER_PENDING = "pending"
    ANSWER_IN = "in"
    ANSWER_OUT = "out"
    ANSWER_CHOICES = (
        (ANSWER_PENDING, "No answer"),
        (ANSWER_IN, "In"),
        (ANSWER_OUT, "Sitting out"),
    )
    # Why this pilot was invited, shown as "Invited as" on the Invites tab.
    SOURCE_FIRST_WEEK = "first_week"
    SOURCE_MORE_FLEETS = "more_fleets"
    SOURCE_PILOT = "pilot"
    SOURCE_TRIBE_GROUP = "tribe_group"
    SOURCE_CORPORATION = "corporation"
    # Picked to bring one of the ships the fleet needs; source_name is the
    # ship target's name.
    SOURCE_SEAT = "seat"

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="invites"
    )
    wave = models.ForeignKey(
        EveFleetInviteWave, on_delete=models.CASCADE, related_name="invites"
    )
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="fleet_invites"
    )
    answer = models.CharField(
        max_length=16, choices=ANSWER_CHOICES, default=ANSWER_PENDING
    )
    answered_at = models.DateTimeField(null=True, blank=True)
    CONFIDENCE_HIGH = "high"
    CONFIDENCE_MEDIUM = "medium"
    CONFIDENCE_LOW = "low"
    CONFIDENCE_CHOICES = (
        (CONFIDENCE_HIGH, "High"),
        (CONFIDENCE_MEDIUM, "Medium: might be 10-15 minutes late"),
        (CONFIDENCE_LOW, "Low: might not make it"),
    )
    # How sure an I'm available pilot is of making it on time. Low keeps
    # their ships off the fleet's counts (docs/fleets/invite-rsvp.md).
    confidence = models.CharField(
        max_length=8, choices=CONFIDENCE_CHOICES, blank=True, default=""
    )
    source_kind = models.CharField(max_length=16, blank=True, default="")
    # The group or corporation's name for those kinds, else blank.
    source_name = models.CharField(max_length=128, blank=True, default="")
    # The hull they were asked to bring, for a "seat" invite.
    ship_type_id = models.IntegerField(null=True, blank=True)
    # The leak trace: when the pilot first opened the fleet page.
    first_viewed_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    # None until the sender tries; False when the DM could not be sent.
    dm_delivered = models.BooleanField(null=True, blank=True)
    dm_channel_id = models.BigIntegerField(null=True, blank=True)
    dm_message_id = models.BigIntegerField(null=True, blank=True)
    reminded_at = models.DateTimeField(null=True, blank=True)
    in_thread = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["eve_fleet", "wave", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["eve_fleet", "user"],
                name="fleets_invite_unique_user",
            )
        ]

    def __str__(self):
        return f"{self.eve_fleet_id} → {self.user_id} ({self.answer})"


class EveFleetShipTarget(models.Model):
    """
    How many of a kind of ship the FC wants, e.g. 40 Dreads. A line counts
    the hulls in ``ship_type_ids`` and every hull in an EVE group in
    ``group_ids``; each signed-up character counts once per line.
    """

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="ship_targets"
    )
    name = models.CharField(max_length=64)
    target = models.PositiveSmallIntegerField()
    order = models.PositiveSmallIntegerField(default=0)
    ship_type_ids = models.JSONField(default=list, blank=True)
    group_ids = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["eve_fleet", "order", "id"]

    def __str__(self):
        return f"{self.eve_fleet_id} {self.name} ×{self.target}"


class FleetInviteFeedbackRound(models.Model):
    """One sending of the fleet-invite feedback form. There is only one."""

    STATUS_OPEN = "open"
    STATUS_CLOSED = "closed"
    STATUS_CHOICES = (
        (STATUS_OPEN, "Open"),
        (STATUS_CLOSED, "Closed"),
    )

    key = models.CharField(max_length=40, unique=True)
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default=STATUS_OPEN
    )
    # The start of the invite window that was frozen at send.
    since = models.DateTimeField()
    opened_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-opened_at", "-id"]

    def __str__(self):
        return f"{self.key} ({self.status})"


class FleetInviteFeedback(models.Model):
    """One pilot's frozen invites and, once they submit, their answers."""

    COHORT_ANSWERED = "answered"
    COHORT_NO_ANSWER = "no_answer"
    COHORT_CHOICES = (
        (COHORT_ANSWERED, "Answered every invite"),
        (COHORT_NO_ANSWER, "Left one unanswered"),
    )

    round = models.ForeignKey(
        FleetInviteFeedbackRound,
        on_delete=models.CASCADE,
        related_name="responses",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="fleet_invite_feedback",
    )
    cohort = models.CharField(max_length=16, choices=COHORT_CHOICES)
    # Qualifying invites, newest fleet first. A private fleet stores no
    # objective: title is blank and private is true.
    invites = models.JSONField(default=list, blank=True)
    answers = models.JSONField(default=dict, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    reminded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["round", "user"],
                name="fleets_invite_feedback_one_per_pilot",
            )
        ]

    def __str__(self):
        return f"{self.round_id} → {self.user_id} ({self.cohort})"


class EveFleetMail(models.Model):
    """
    An in-game mail an FC sends to the pilots of their fleet, from their own
    character. At most ``fleets.helpers.fleet_mail.MAX_MAILS_PER_FLEET`` per
    fleet. The body is kept so a failed batch can be sent again; it is never
    logged. Recipients are split into ``EveFleetMailBatch`` rows of at most
    50 characters (ESI's limit). See docs/fleets/fc-mail.md.
    """

    RECIPIENTS_ALL = "all"
    RECIPIENTS_SIGNED_UP = "signed_up"
    RECIPIENTS_ROLE = "role"
    RECIPIENTS_MISSED = "missed"
    RECIPIENT_CHOICES = (
        (RECIPIENTS_ALL, "Everyone who was in the fleet"),
        (RECIPIENTS_SIGNED_UP, "Pilots who signed up"),
        (RECIPIENTS_ROLE, "Pilots in a role"),
        (RECIPIENTS_MISSED, "Signed up but never in the fleet"),
    )

    eve_fleet = models.ForeignKey(
        EveFleet, on_delete=models.CASCADE, related_name="mails"
    )
    sender_user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fleet_mails",
    )
    sender_character_id = models.BigIntegerField()
    sender_character_name = models.CharField(max_length=255, blank=True)
    subject = models.CharField(max_length=1000)
    body = models.TextField()
    recipient_filter = models.CharField(
        max_length=16, choices=RECIPIENT_CHOICES, default=RECIPIENTS_ALL
    )
    # Set when the filter is "role": one of EveFleetInstanceMemberRole.
    recipient_role = models.CharField(max_length=32, blank=True, default="")
    recipient_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["eve_fleet", "created_at"])]

    def __str__(self):
        return f"Mail {self.pk} for fleet {self.eve_fleet_id}"


class EveFleetMailBatch(models.Model):
    """One ESI mail of an ``EveFleetMail``: up to 50 character recipients."""

    STATUS_QUEUED = "queued"
    STATUS_SENT = "sent"
    STATUS_RETRYING = "retrying"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = (
        (STATUS_QUEUED, "Queued"),
        (STATUS_SENT, "Sent"),
        (STATUS_RETRYING, "Retrying"),
        (STATUS_FAILED, "Failed"),
    )

    mail = models.ForeignKey(
        EveFleetMail, on_delete=models.CASCADE, related_name="batches"
    )
    recipient_ids = models.JSONField(default=list)
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default=STATUS_QUEUED
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.CharField(max_length=255, blank=True, default="")
    # Recipients ESI refused for a CSPA charge (we always send approved_cost
    # 0): they were not mailed and a retry would be refused again.
    refused_ids = models.JSONField(default=list, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["mail", "status"])]

    def __str__(self):
        return f"Batch {self.pk} of mail {self.mail_id} ({self.status})"
