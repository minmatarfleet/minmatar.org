from datetime import timedelta

from django.conf import settings
from django.db import models


class PrivateAssets(models.Model):
    """A pilot who keeps their assets to themselves: a row means private.

    Organizers, directors and haulers then see nothing of theirs, and no
    total counts it.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="private_assets",
    )
    since = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "private assets"

    def __str__(self):
        return f"{self.user} keeps their assets private"


class HullUse(models.Model):
    """When any of a pilot's characters last flew a hull they own, and whether
    one of them can. Rebuilt whole every few hours (`helpers/hull_use.py`):
    a page can't scan every fleet and killmail."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hull_uses",
    )
    type_id = models.IntegerField()
    # Null when no fleet or killmail has one of them in it.
    last_used = models.DateTimeField(null=True)
    # Null when we can't tell: skills we haven't read.
    can_fly = models.BooleanField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "type_id"], name="hull_use_user_type"
            )
        ]

    def __str__(self):
        return f"{self.user_id}: {self.type_id}"


class AssetOrganizer(models.Model):
    """An executor superusers picked to see the alliance's assets and ask
    pilots about them. It counts only while they are in the alliance
    (`helpers/scopes.py`)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="asset_organizer",
    )
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user} organizes idle assets"


class AssetAsk(models.Model):
    """One pilot asked about one kind of ship or item in one place."""

    class Kind(models.TextChoices):
        SHIP = "ship", "Bring a ship"
        ITEM = "item", "Sell an item"

    class Answer(models.TextChoices):
        NONE = "", "No answer yet"
        MOVING = "moving", "Moving it"
        SELLING = "selling", "Selling it"
        KEEPING = "keeping", "Keeping it there"

    pilot = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="asset_asks",
    )
    asked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="asset_asks_sent",
    )
    kind = models.CharField(max_length=8, choices=Kind.choices)
    type_id = models.IntegerField()
    type_name = models.CharField(max_length=255)
    count = models.PositiveIntegerField()
    from_location_id = models.BigIntegerField()
    # Null for items: they are sold where they lie.
    to_location_id = models.BigIntegerField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    answer = models.CharField(
        max_length=8, choices=Answer.choices, blank=True, default=Answer.NONE
    )
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["pilot", "created_at"], name="asset_ask_pilot"
            ),
            models.Index(
                fields=["asked_by", "created_at"], name="asset_ask_sender"
            ),
        ]

    def __str__(self):
        return f"Ask {self.pk}"


class AssetsRecord(models.Model):
    """Who opened other pilots' assets, asked about them, or changed who may.
    Only superusers read it. It names no pilot together with a place."""

    class Action(models.TextChoices):
        OPENED = "opened", "Opened"
        ASKED = "asked", "Asked"
        ORGANIZERS = "organizers", "Changed the organizers"

    by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    action = models.CharField(max_length=12, choices=Action.choices)
    what = models.CharField(max_length=255)

    class Meta:
        ordering = ["-at", "-id"]

    def __str__(self):
        return f"{self.by}: {self.what}"


class ExportOffer(models.Model):
    """A freighter pilot buys idle ships at one station, to sell in Jita. The
    ships and the ISK change hands by contract in game, never here."""

    # A pilot who said yes and made no contract by then isn't waited for.
    YES_LASTS = timedelta(days=14)

    hauler = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="export_offers",
    )
    # Who the contracts are made out to: the hauler's main at the time.
    buyer = models.ForeignKey(
        "eveonline.EveCharacter", on_delete=models.CASCADE, related_name="+"
    )
    location_id = models.BigIntegerField()
    percent = models.PositiveSmallIntegerField()
    budget = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    until = models.DateTimeField()
    stopped_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["until"], name="export_offer_until")]

    def __str__(self):
        return f"Export offer {self.pk}"


class ExportInvite(models.Model):
    """One pilot who got an offer. It can be accepted once."""

    offer = models.ForeignKey(
        ExportOffer, on_delete=models.CASCADE, related_name="invites"
    )
    pilot = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="export_invites",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["offer", "pilot"], name="export_invite_once"
            )
        ]
        indexes = [
            models.Index(
                fields=["pilot", "created_at"], name="export_invite_pilot"
            )
        ]

    def __str__(self):
        return f"Export invite {self.pk}"


class ExportContract(models.Model):
    """What a pilot who said yes contracts from one of their characters."""

    invite = models.ForeignKey(
        ExportInvite, on_delete=models.CASCADE, related_name="contracts"
    )
    character = models.ForeignKey(
        "eveonline.EveCharacter", on_delete=models.CASCADE, related_name="+"
    )
    price = models.BigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["invite", "character"], name="export_contract_once"
            )
        ]

    def __str__(self):
        return f"Export contract {self.pk}"


class ExportContractShip(models.Model):
    contract = models.ForeignKey(
        ExportContract, on_delete=models.CASCADE, related_name="ships"
    )
    type_id = models.IntegerField()
    type_name = models.CharField(max_length=255)
    count = models.PositiveIntegerField()

    def __str__(self):
        return f"{self.count} {self.type_name}"
