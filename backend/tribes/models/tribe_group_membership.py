from django.db import models, transaction


class TribeGroupMembership(models.Model):
    """
    A player's membership in a TribeGroup.
    Exactly one row per (user, tribe_group) pair — enforced by a unique constraint.
    Status transitions (pending → active → inactive) are all tracked in
    TribeGroupMembershipHistory. Re-applying after going inactive resets
    this same row back to pending rather than creating a new one.
    """

    STATUS_PENDING = "pending"
    STATUS_ACTIVE = "active"
    STATUS_INACTIVE = "inactive"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_ACTIVE, "Active"),
        (STATUS_INACTIVE, "Inactive"),
    ]

    user = models.ForeignKey(
        "auth.User", on_delete=models.CASCADE, related_name="tribe_memberships"
    )
    tribe_group = models.ForeignKey(
        "tribes.TribeGroup",
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    rank = models.ForeignKey(
        "tribes.TribeGroupRank",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="memberships",
    )
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    requirement_snapshot = models.JSONField(
        null=True,
        blank=True,
        help_text="Per-character compliance dict computed at submission time, stored for reviewer.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_tribe_memberships",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    left_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Set when status becomes inactive.",
    )
    reapply_after = models.DateTimeField(
        null=True,
        blank=True,
        help_text=(
            "Set when a chief declines with a wait: the pilot can't apply "
            "again before this time."
        ),
    )
    removed_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="removed_tribe_memberships",
    )

    # ------------------------------------------------------------------
    # Transient attributes — set by callers before .save() to pass
    # context into the post_save signal without persisting extra data.
    # These are never stored in the database.
    # ------------------------------------------------------------------
    #: User who triggered the status change (written to history).
    history_changed_by = None
    #: Machine-readable reason when transitioning to inactive
    #: (e.g. "denied", "left", "removed").
    history_inactive_reason = ""
    #: Why a chief declined or removed (a DECISION_REASONS key).
    history_decision_reason = ""
    #: The chief's message to the pilot with the decision.
    history_message = ""
    #: Snapshot of status before save, populated by the pre_save signal.
    history_pre_save_status = None
    #: Snapshot of rank_id before save, populated by the pre_save signal.
    history_pre_save_rank_id = None

    def __str__(self):
        return f"{self.user} in {self.tribe_group} ({self.status})"

    def save(self, *args, **kwargs):
        if (
            self.rank_id is not None
            and self.rank.tribe_group_id != self.tribe_group_id
        ):
            raise ValueError("Rank must belong to the membership tribe group.")
        # Atomic so post_save Discord group sync failures roll back status/rank
        # changes (Discord roles must stay accurate). See docs/auth/discord-groups.md.
        with transaction.atomic():
            super().save(*args, **kwargs)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["tribe_group", "user"],
                name="tribes_tribegroupmembership_unique_per_user_group",
            )
        ]


class TribeGroupMembershipCharacter(models.Model):
    """
    Current roster: records which EveCharacters are actively committed to a membership.
    This is the live state only — no audit fields here.
    All history (when added, when removed, why) lives in TribeGroupMembershipCharacterHistory.
    """

    membership = models.ForeignKey(
        "tribes.TribeGroupMembership",
        on_delete=models.CASCADE,
        related_name="characters",
    )
    character = models.ForeignKey(
        "eveonline.EveCharacter",
        on_delete=models.CASCADE,
        related_name="tribe_commitments",
    )

    def __str__(self):
        return f"{self.character} → {self.membership.tribe_group}"

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["membership", "character"],
                name="tribes_tribegroupmembershipchar_unique_per_membership",
            )
        ]
