from django.db import models, transaction
from eveuniverse.models import EveFaction

from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from groups.features.types import FeatureScope

# Create your models here.


class AffiliationType(models.Model):
    """Automatically assigned groups based on character, corporation, alliance or faction."""

    name = models.CharField(max_length=64)
    description = models.TextField(null=True, blank=True)
    image_url = models.URLField(null=True, blank=True)
    group = models.OneToOneField("auth.Group", on_delete=models.CASCADE)
    priority = models.IntegerField(unique=True)
    characters = models.ManyToManyField(EveCharacter, blank=True)
    corporations = models.ManyToManyField(EveCorporation, blank=True)
    alliances = models.ManyToManyField(EveAlliance, blank=True)
    factions = models.ManyToManyField(EveFaction, blank=True)
    default = models.BooleanField(default=False)
    requires_trial = models.BooleanField(
        default=False,
        help_text="When True, users who first get this affiliation start as trial.",
    )

    def __str__(self):
        return self.group.name


class UserCommunityStatus(models.Model):
    """Current community status for a user (trial, active, on_leave, alumni). Overrides effective group.

    Alumni are former members who aren't coming back, honoured with a
    write-up from their CEO: like On Leave they lose the affiliation group,
    and they are left out of community metrics and hygiene passes.
    """

    STATUS_ACTIVE = "active"
    STATUS_TRIAL = "trial"
    STATUS_ON_LEAVE = "on_leave"
    STATUS_ALUMNI = "alumni"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_TRIAL, "Trial"),
        (STATUS_ON_LEAVE, "On Leave"),
        (STATUS_ALUMNI, "Alumni"),
    ]
    # Statuses whose pilots are away: tasks pause, no reminders or messages,
    # alliance features are closed.
    AWAY_STATUSES = (STATUS_ON_LEAVE, STATUS_ALUMNI)

    user = models.OneToOneField(
        "auth.User",
        on_delete=models.CASCADE,
        related_name="community_status",
    )
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
    )

    class Meta:
        verbose_name_plural = "User community statuses"

    def __str__(self):
        return f"{self.user} — {self.get_status_display()}"

    def save(self, *args, **kwargs):
        # Atomic so post_save community group sync failures roll back status.
        # See docs/auth/discord-groups.md.
        with transaction.atomic():
            super().save(*args, **kwargs)


class UserCommunityStatusHistory(models.Model):
    """Append-only audit log for community status changes."""

    STATUS_ACTIVE = "active"
    STATUS_TRIAL = "trial"
    STATUS_ON_LEAVE = "on_leave"
    STATUS_ALUMNI = "alumni"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_TRIAL, "Trial"),
        (STATUS_ON_LEAVE, "On Leave"),
        (STATUS_ALUMNI, "Alumni"),
    ]

    user = models.ForeignKey(
        "auth.User",
        on_delete=models.CASCADE,
        related_name="community_status_history",
    )
    from_status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        null=True,
        blank=True,
    )
    to_status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
    )
    changed_at = models.DateTimeField(auto_now_add=True)
    changed_by = models.ForeignKey(
        "auth.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="community_status_changes_made",
    )
    reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-changed_at"]
        verbose_name_plural = "User community status histories"

    def __str__(self):
        from_status = self.from_status or "?"
        return f"{self.user} {from_status} → {self.to_status} at {self.changed_at}"


class UserAffiliation(models.Model):
    """One to one relationship table between Affiliation and User"""

    affiliation = models.ForeignKey(AffiliationType, on_delete=models.CASCADE)
    user = models.ForeignKey("auth.User", on_delete=models.CASCADE)

    class Meta:
        unique_together = ("affiliation", "user")

    def __str__(self):
        return f"{self.user} - {self.affiliation}"

    def save(self, *args, **kwargs):
        # Atomic so post_save community group sync failures roll back affiliation.
        # See docs/auth/discord-groups.md.
        with transaction.atomic():
            super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        # Atomic so post_delete community group sync failures roll back delete.
        with transaction.atomic():
            super().delete(*args, **kwargs)


class EveCorporationGroup(models.Model):
    """Represents a Discord group corresponding to an EveCorporation."""

    GROUP_TYPE_MEMBER = "member"
    GROUP_TYPE_RECRUITER = "recruiter"
    GROUP_TYPE_DIRECTOR = "director"
    GROUP_TYPE_GUNNER = "gunner"
    GROUP_TYPE_CHOICES = [
        (GROUP_TYPE_MEMBER, "Member"),
        (GROUP_TYPE_RECRUITER, "Recruiter"),
        (GROUP_TYPE_DIRECTOR, "Director"),
        (GROUP_TYPE_GUNNER, "Gunner"),
    ]

    # group is the Django authorization group that corresponds to this entity
    group = models.OneToOneField("auth.Group", on_delete=models.CASCADE)

    corporation = models.ForeignKey(EveCorporation, on_delete=models.CASCADE)

    # When set, this is one of the generated role groups (member/recruiter/director/gunner).
    # Null for legacy single group per corporation (treated as member).
    group_type = models.CharField(
        max_length=20,
        choices=GROUP_TYPE_CHOICES,
        null=True,
        blank=True,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("corporation", "group_type"),
                name="groups_evecorporationgroup_corporation_group_type_uniq",
            )
        ]

    def __str__(self):
        return str(self.group.name)


class PilotFeature(models.Model):
    """Admin-wired authorization feature synced from the code registry."""

    code = models.CharField(max_length=64, unique=True)
    label = models.CharField(max_length=128)
    description = models.TextField(blank=True)
    scope = models.CharField(max_length=32, choices=FeatureScope.choices)
    legacy_permission = models.CharField(
        max_length=100, blank=True, default=""
    )
    staff_permission = models.CharField(max_length=100, blank=True, default="")
    affiliations = models.ManyToManyField(AffiliationType, blank=True)
    tribe_groups = models.ManyToManyField("tribes.TribeGroup", blank=True)
    auth_groups = models.ManyToManyField("auth.Group", blank=True)
    deny_community_statuses = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Pilot feature"
        verbose_name_plural = "Pilot features"
        ordering = ["code"]

    def __str__(self):
        return str(self.label or self.code)


class FeatureAudience(models.Model):
    """Who can see an ``audience`` feature: only added pilots, or everyone in
    the alliance. No row means only added pilots, with nobody added.

    Its settings page changes it through ``groups.helpers.feature_audience``.
    """

    code = models.CharField(max_length=64, unique=True)
    # The list is kept while this is on.
    everyone = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return (
            f"{self.code}: {'everyone' if self.everyone else 'added pilots'}"
        )


class FeatureAudiencePilot(models.Model):
    """A pilot added to a feature's audience. Covers all their characters."""

    audience = models.ForeignKey(
        FeatureAudience, on_delete=models.CASCADE, related_name="pilots"
    )
    user = models.ForeignKey(
        "auth.User", on_delete=models.CASCADE, related_name="+"
    )
    added_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["audience", "user"],
                name="groups_featureaudience_pilot",
            )
        ]

    def __str__(self):
        return f"{self.user} on {self.audience_id}"


class CorporationAffiliationChange(models.Model):
    """A corporation put on, or taken off, an affiliation type's list
    from the site (#3004)."""

    ACTION_ADDED = "added"
    ACTION_REMOVED = "removed"
    ACTION_CHOICES = [
        (ACTION_ADDED, "Added"),
        (ACTION_REMOVED, "Removed"),
    ]

    corporation = models.ForeignKey(
        EveCorporation, on_delete=models.CASCADE, related_name="+"
    )
    affiliation = models.ForeignKey(
        AffiliationType,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # Kept so the entry still reads after the type is deleted.
    affiliation_name = models.CharField(max_length=150)
    action = models.CharField(max_length=16, choices=ACTION_CHOICES)
    changed_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at", "-id"]
        indexes = [
            models.Index(
                fields=["corporation", "-changed_at"],
                name="groups_corpaff_corp_at_idx",
            )
        ]

    def __str__(self):
        return (
            f"{self.corporation} {self.action} {self.affiliation_name} "
            f"at {self.changed_at}"
        )
