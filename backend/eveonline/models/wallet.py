"""A character's own wallet and market orders, read from ESI.

Synced by the ``wallet`` and ``orders`` character sync sections
(``eveonline.character_sync``) for every character whose token holds the
scope. Both scopes are in Basic since 2026-12, so they reach a pilot the
next time they log in.
"""

from django.db import models


class EveCharacterWallet(models.Model):
    """The character's ISK balance at the last sync
    (esi-wallet.read_character_wallet.v1)."""

    character = models.OneToOneField(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="wallet",
    )
    balance = models.DecimalField(max_digits=32, decimal_places=2)
    synced_at = models.DateTimeField()

    def __str__(self):
        return f"Wallet {self.character_id}: {self.balance}"


class EveCharacterWalletJournalEntry(models.Model):
    """One wallet journal row (esi-wallet.read_character_wallet.v1).

    Only the unique index for now: add an index with the feature that
    reads by date or type (this table grows by millions of rows a year).

    ESI returns the last 30 days; rows are kept after they leave that window.
    A transfer between two of a pilot's characters is one ``ref_id`` in both
    journals, so it is unique per character, not globally.
    """

    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="wallet_journal_entries",
        # The unique (character, ref_id) index leads with it.
        db_index=False,
    )
    ref_id = models.BigIntegerField()
    date = models.DateTimeField()
    ref_type = models.CharField(max_length=64)
    amount = models.DecimalField(
        max_digits=32, decimal_places=2, null=True, blank=True
    )
    balance = models.DecimalField(
        max_digits=32, decimal_places=2, null=True, blank=True
    )
    description = models.TextField(blank=True)
    reason = models.TextField(blank=True)
    first_party_id = models.BigIntegerField(null=True, blank=True)
    second_party_id = models.BigIntegerField(null=True, blank=True)
    context_id = models.BigIntegerField(null=True, blank=True)
    context_id_type = models.CharField(max_length=32, blank=True)
    tax = models.DecimalField(
        max_digits=32, decimal_places=2, null=True, blank=True
    )
    tax_receiver_id = models.BigIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "ref_id"],
                name="eveonline_charjournal_character_ref",
            )
        ]
        verbose_name = "character wallet journal entry"
        verbose_name_plural = "character wallet journal entries"

    def __str__(self):
        return f"Journal {self.ref_id} ({self.character_id}, {self.ref_type})"


class EveCharacterWalletTransaction(models.Model):
    """One market transaction (esi-wallet.read_character_wallet.v1)."""

    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="wallet_transactions",
        # The unique (character, transaction_id) index leads with it.
        db_index=False,
    )
    transaction_id = models.BigIntegerField()
    date = models.DateTimeField()
    type_id = models.IntegerField()
    quantity = models.IntegerField()
    unit_price = models.DecimalField(max_digits=32, decimal_places=2)
    client_id = models.BigIntegerField()
    location_id = models.BigIntegerField()
    is_buy = models.BooleanField()
    is_personal = models.BooleanField()
    journal_ref_id = models.BigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "transaction_id"],
                name="eveonline_chartxn_character_txn",
            )
        ]

    def __str__(self):
        side = "buy" if self.is_buy else "sell"
        return (
            f"Transaction {self.transaction_id} ({self.character_id}, {side})"
        )


class EveCharacterMarketOrder(models.Model):
    """A market order the character placed, open or from the last 90 days
    of history (esi-markets.read_character_orders.v1). Includes orders placed
    on behalf of the corporation (``is_corporation``)."""

    STATE_OPEN = "open"
    STATE_CANCELLED = "cancelled"
    STATE_EXPIRED = "expired"
    # Gone from the open list but not yet in history (ESI caches history
    # for up to an hour). The next sync replaces it with history's state.
    STATE_CLOSED = "closed"
    STATE_CHOICES = (
        (STATE_OPEN, "Open"),
        (STATE_CANCELLED, "Cancelled"),
        (STATE_EXPIRED, "Expired"),
        (STATE_CLOSED, "Closed"),
    )

    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="market_orders",
        # The unique (character, order_id) index leads with it.
        db_index=False,
    )
    order_id = models.BigIntegerField()
    type_id = models.IntegerField()
    region_id = models.IntegerField()
    location_id = models.BigIntegerField()
    range = models.CharField(max_length=16)
    is_buy_order = models.BooleanField(default=False)
    is_corporation = models.BooleanField(default=False)
    price = models.DecimalField(max_digits=32, decimal_places=2)
    volume_total = models.IntegerField()
    volume_remain = models.IntegerField()
    min_volume = models.IntegerField(null=True, blank=True)
    escrow = models.DecimalField(
        max_digits=32, decimal_places=2, null=True, blank=True
    )
    issued = models.DateTimeField()
    duration = models.PositiveIntegerField()
    state = models.CharField(max_length=16, choices=STATE_CHOICES)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "order_id"],
                name="eveonline_charorder_character_order",
            )
        ]

    def __str__(self):
        side = "buy" if self.is_buy_order else "sell"
        return f"Order {self.order_id} ({self.character_id}, {side}, {self.state})"
