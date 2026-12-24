from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone

from eveonline.helpers.characters import user_primary_character
from eveonline.models import EveCorporation


# Create your models here.
class EveCorporationApplication(models.Model):
    """Corporation application model"""

    # Why a reviewer rejected the application. Reviewers only: never put in
    # the applicant's Discord thread or the applicant's own API view (#3539).
    REJECTION_NO_REPLY = "no_reply"
    REJECTION_REQUIREMENTS = "requirements"
    REJECTION_NOT_A_FIT = "not_a_fit"
    REJECTION_OTHER_CORP = "other_corp"
    REJECTION_SECURITY = "security"
    REJECTION_OTHER = "other"
    REJECTION_REASON_CHOICES = [
        (REJECTION_NO_REPLY, "Stopped replying"),
        (REJECTION_REQUIREMENTS, "Doesn't meet our requirements"),
        (REJECTION_NOT_A_FIT, "Not a fit for this corporation"),
        (REJECTION_OTHER_CORP, "Better fit for another corporation"),
        (REJECTION_SECURITY, "Security concern"),
        (REJECTION_OTHER, "Other"),
    ]
    REJECTION_NOTE_MAX_LENGTH = 500

    status_choices = (
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
    )
    status = models.CharField(
        max_length=10, choices=status_choices, default="pending"
    )
    description = models.TextField(blank=True)
    corporation_id = models.BigIntegerField()
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    processed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name="processed_by",
        blank=True,
        null=True,
    )
    discord_thread_id = models.BigIntegerField(blank=True, null=True)
    # db_default: the release still running during a deploy inserts rows
    # without these columns (docs/architecture/deploys.md).
    rejection_reason = models.CharField(
        max_length=16,
        choices=REJECTION_REASON_CHOICES,
        blank=True,
        default="",
        db_default="",
    )
    rejection_note = models.CharField(
        max_length=REJECTION_NOTE_MAX_LENGTH,
        blank=True,
        default="",
        db_default="",
    )
    # Set by the transfer endpoint: the receiving corporation's recruiter
    # clock starts here (applications.nudges).
    transferred_at = models.DateTimeField(blank=True, null=True)
    # Staff set this (Django admin) to hold stall nudges in the
    # thread until then, e.g. while the applicant leaves their old corp.
    nudges_paused_until = models.DateTimeField(
        blank=True,
        null=True,
        help_text=(
            "No stall nudges in the Discord thread until this time. "
            "The quiet clock restarts when it passes."
        ),
    )

    # The recruitment link they came through, kept from the corporation quiz.
    outreach = models.ForeignKey(
        "recruitment.ScoutOutreach",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="applications",
    )

    def __str__(self):
        primary_character = user_primary_character(self.user)
        corp_name = corporation_name_for_application(self)
        if primary_character:
            return f"{primary_character.character_name}'s application to {corp_name}"
        return f"{self.user}'s application to {corp_name}"


def open_application_for_user(user):
    """The applicant's pending corporation application, if they have one."""
    return (
        EveCorporationApplication.objects.filter(user=user, status="pending")
        .order_by("-created_at", "-id")
        .first()
    )


def corporation_name_for_application(application) -> str:
    corporation = EveCorporation.objects.filter(
        corporation_id=application.corporation_id
    ).first()
    return corporation.name if corporation else str(application.corporation_id)


def open_application_detail(application) -> str:
    name = corporation_name_for_application(application)
    return (
        f"You already have an open application to {name}. "
        "Wait for a decision before applying again."
    )


class ApplicationNudge(models.Model):
    """One stall nudge the bot posted in an application's Discord thread.

    ``quiet_since`` is when the quiet stretch began (the last message
    that wasn't a bot's, or the application, transfer or pause end if
    later). A step is posted at most once per quiet stretch, which the
    unique constraint enforces; see applications.nudges.
    """

    STEP_NO_REPLY = "no_reply"
    STEP_QUIET = "quiet"
    STEP_STILL_QUIET = "still_quiet"
    STEP_CHOICES = [
        (STEP_NO_REPLY, "Recruiters pinged: no reply yet"),
        (STEP_QUIET, "Applicant and recruiters pinged"),
        (STEP_STILL_QUIET, "Applicant and recruiters pinged again"),
    ]

    application = models.ForeignKey(
        EveCorporationApplication,
        on_delete=models.CASCADE,
        related_name="nudges",
    )
    step = models.CharField(max_length=32, choices=STEP_CHOICES)
    quiet_since = models.DateTimeField()
    corporation_id = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["application", "step", "quiet_since"],
                name="application_nudge_once_per_stall",
            )
        ]

    def __str__(self):
        return f"{self.application_id} {self.step} ({self.quiet_since})"


class CorporationRequirement(models.Model):
    """One recruitment rule a corporation asks of applicants.

    The site checks it against the applicant's characters. Required rules
    gate the apply button; preferred rules only show. The corp's free-text
    ``EveCorporation.requirements`` lines stay as interview topics, so a
    corp with no rules here keeps working exactly as before.
    Params per kind are validated in applications.requirements.rules.
    """

    KIND_SHIPS = "ships"
    KIND_KILLS = "kills"
    KIND_SKILL_POINTS = "skill_points"
    KIND_CHARACTER_AGE = "character_age"
    KIND_PRIME_TIME = "prime_time"
    KIND_CHOICES = [
        (KIND_SHIPS, "Fly a doctrine or role"),
        (KIND_KILLS, "Kills over time"),
        (KIND_SKILL_POINTS, "Skill points"),
        (KIND_CHARACTER_AGE, "Character age"),
        (KIND_PRIME_TIME, "Plays in our prime time"),
    ]

    WHO_MAIN = "main"
    WHO_ANY = "any"
    WHO_OTHER_ACCOUNT = "other_account"
    WHO_CHOICES = [
        (WHO_MAIN, "Main"),
        (WHO_ANY, "Any character"),
        (WHO_OTHER_ACCOUNT, "An alt on another account"),
    ]

    IMPORTANCE_REQUIRED = "required"
    IMPORTANCE_PREFERRED = "preferred"
    IMPORTANCE_CHOICES = [
        (IMPORTANCE_REQUIRED, "Required"),
        (IMPORTANCE_PREFERRED, "Preferred"),
    ]

    corporation = models.ForeignKey(
        EveCorporation,
        on_delete=models.CASCADE,
        related_name="recruitment_requirements",
    )
    kind = models.CharField(max_length=32, choices=KIND_CHOICES)
    params = models.JSONField(default=dict, blank=True)
    who = models.CharField(max_length=16, choices=WHO_CHOICES, default=WHO_ANY)
    importance = models.CharField(
        max_length=16,
        choices=IMPORTANCE_CHOICES,
        default=IMPORTANCE_PREFERRED,
    )
    position = models.IntegerField(default=0)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["corporation", "position", "id"]

    def __str__(self):
        return f"{self.corporation.name}: {self.kind} ({self.importance})"


class AcademyGraduationReview(models.Model):
    """One decision at an Academy pilot's graduation review.

    The Academy reviews each pilot once they have been in L3ARN for six
    months (applications.graduation). The latest review for a person is the
    one that counts; older rows stay as their history.
    """

    DECISION_GRADUATE = "graduate"
    DECISION_KEEP = "keep"
    DECISION_RELEASE = "release"
    DECISION_CHOICES = [
        (DECISION_GRADUATE, "Graduate"),
        (DECISION_KEEP, "Keep in Academy"),
        (DECISION_RELEASE, "Release"),
    ]

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="academy_reviews"
    )
    # The main at the time of the review, so the history reads right after
    # the person changes main.
    character_id = models.BigIntegerField()
    decision = models.CharField(max_length=16, choices=DECISION_CHOICES)
    # Corporations a graduate is routed to (EVE corporation ids), first is
    # the one picked; empty for keep and release.
    corporation_ids = models.JSONField(default=list, blank=True)
    note = models.TextField(blank=True, max_length=1000)
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="academy_reviews_given",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return f"{self.user} - {self.decision} ({self.created_at:%Y-%m-%d})"


class AssociateRequest(models.Model):
    """A CEO asking to bring their corporation into Associates.

    The help ticket is opened from it, and whoever answers BUILD tickets
    accepts it in EVE or says what is missing (applications.associates).
    """

    STATUS_WAITING = "waiting"
    STATUS_FIXING = "fixing"
    STATUS_ACCEPTED = "accepted"
    STATUS_WITHDRAWN = "withdrawn"
    STATUS_CHOICES = [
        (STATUS_WAITING, "Waiting for us"),
        (STATUS_FIXING, "Waiting for the CEO"),
        (STATUS_ACCEPTED, "Accepted in EVE"),
        (STATUS_WITHDRAWN, "Withdrawn"),
    ]
    OPEN_STATUSES = (STATUS_WAITING, STATUS_FIXING)

    FIX_NO_APPLICATION = "no_application"
    FIX_TRANSFERS_ON = "transfers_on"
    FIX_OTHER = "other"
    FIX_CHOICES = [
        (FIX_NO_APPLICATION, "No application in EVE"),
        (FIX_TRANSFERS_ON, "Structure transfers are on"),
        (FIX_OTHER, "Something else"),
    ]

    corporation_id = models.BigIntegerField(db_index=True)
    # corporation_id while the request is open, else null. Unique, so two
    # presses can't open two tickets for one corporation.
    open_corporation_id = models.BigIntegerField(
        null=True, blank=True, unique=True, editable=False
    )
    corporation_name = models.CharField(max_length=255)
    member_count = models.PositiveIntegerField(default=0)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="associate_requests"
    )
    ceo_character_id = models.BigIntegerField()
    ceo_name = models.CharField(max_length=255)
    # False: ESI couldn't be read for it, so the CEO's word is all we have.
    structures_checked = models.BooleanField(default=False)
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default=STATUS_WAITING
    )
    # When it last became the reader's turn ("Waiting 2 h", and the clock
    # for a CEO who never comes back).
    status_since = models.DateTimeField(default=timezone.now)
    fix_reason = models.CharField(
        max_length=16, choices=FIX_CHOICES, blank=True
    )
    fix_note = models.CharField(max_length=300, blank=True)
    ticket = models.OneToOneField(
        "help_tickets.HelpTicket",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="associate_request",
    )
    # The ticket's first message; set once it is posted.
    ticket_message_id = models.BigIntegerField(null=True, blank=True)
    decided_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "status_since"])]

    def __str__(self):
        return f"{self.corporation_name} ({self.status})"

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES

    def save(self, *args, **kwargs):
        self.open_corporation_id = (
            self.corporation_id if self.is_open else None
        )
        return super().save(*args, **kwargs)
