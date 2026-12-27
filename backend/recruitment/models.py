from django.conf import settings
from django.db import models

from recruitment import quiz


class ForumRecruitmentPost(models.Model):
    """
    A corporation's recruitment thread in the EVE Online forums'
    Recruitment Center. Unlike Reddit, the thread is never re-posted: the
    corporation keeps one thread and bumps it.
    """

    corporation = models.OneToOneField(
        "eveonline.EveCorporation",
        on_delete=models.CASCADE,
        related_name="forum_recruitment_post",
    )
    url = models.URLField(
        help_text="Canonical thread URL: "
        "https://forums.eveonline.com/t/<slug>/<topic_id>",
    )
    topic_id = models.PositiveIntegerField(
        help_text="Discourse topic id, parsed from the URL."
    )
    title = models.CharField(
        max_length=255,
        blank=True,
        help_text="Thread title from the forum; blank if it couldn't be "
        "fetched.",
    )
    linked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    last_bumped_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.corporation}: {self.title or self.url}"


class ScoutOutreach(models.Model):
    """
    A tracked recruitment link. Most are for one reply the recruitment scout
    drafted to a pilot's looking-for-corp post; the others have a name and no
    thread (a post of our own, one person, the bot's "apply" answer). The
    code rides in the links (my.minmatar.org/go/<code>/<target>), so a click,
    a finished quiz and an application trace back here.
    """

    SURFACE_CHOICES = [
        ("evejobs", "r/evejobs"),
        ("eve", "r/eve"),
        ("forums", "EVE forums"),
        ("discord", "Discord"),
        ("pilot", "One pilot"),
        ("other", "Somewhere else"),
    ]

    code = models.CharField(max_length=12, unique=True)
    name = models.CharField(
        max_length=100,
        blank=True,
        default="",
        db_default="",
        help_text="What this link is for, such as 'r/evejobs, Dec 23' or a "
        "pilot's name. When it is for one person, tell them in the message "
        "that the link shows us what they did with it.",
    )
    surface = models.CharField(max_length=16, choices=SURFACE_CHOICES)
    thread_url = models.URLField(
        max_length=500,
        unique=True,
        null=True,
        blank=True,
        help_text="The pilot's thread. One code per thread: drafting "
        "again for the same thread reuses it. Empty for a named link.",
    )
    prospect = models.CharField(
        max_length=100,
        blank=True,
        help_text="The pilot's Reddit or forum name.",
    )
    seat = models.CharField(
        max_length=64,
        blank=True,
        help_text="Where the scout routed them: a ticker (TDT, L3ARN), "
        "MFA, or FW redirect.",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.code} {self.get_surface_display()} {self.name or self.thread_url}"


class ScoutOutreachClick(models.Model):
    """A visit through one of a scout reply's tracked links."""

    outreach = models.ForeignKey(
        ScoutOutreach, on_delete=models.CASCADE, related_name="clicks"
    )
    target = models.CharField(
        max_length=32, help_text="discord, learning, corporations..."
    )
    visitor = models.CharField(
        max_length=64,
        help_text="Keyed hash of the client IP, for counting unique "
        "visitors. The IP itself is not stored.",
    )
    user_agent = models.CharField(max_length=255, blank=True)
    is_bot = models.BooleanField(
        default=False,
        help_text="Link-preview crawlers (Discourse onebox, Reddit, "
        "Discord) and scripts. Not counted as clicks.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["outreach", "target"])]

    def __str__(self):
        return f"{self.outreach.code}/{self.target}"


class QuizResult(models.Model):
    """One finished corporation quiz. Nobody signs in for it, so it is kept
    with a hash of the visitor's address, like a click."""

    ACTIVITY_CHOICES = [
        (quiz.SMALL_GANGS, "Small gangs"),
        (quiz.BIG_FLEETS, "Big fleets"),
        (quiz.BLACK_OPS, "Black ops"),
        (quiz.CAPITALS, "Capitals"),
        (quiz.MINING, "Mining"),
        (quiz.EVERYTHING, "A bit of everything"),
    ]
    EXPERIENCE_CHOICES = [
        (quiz.NEW_TO_EVE, "New to EVE"),
        (quiz.NEW_TO_PVP, "New to PvP"),
        (quiz.EXPERIENCED, "Experienced"),
    ]
    CHARACTERS_CHOICES = [
        (quiz.MAIN, "Just my main"),
        (quiz.ALTS, "A few alts"),
        (quiz.CAPITAL_ALTS, "Alts and capitals"),
    ]
    SIZE_CHOICES = [
        (quiz.SMALL, "Small and close-knit"),
        (quiz.BIG, "Big and busy"),
        (quiz.EITHER, "Either is fine"),
    ]

    outreach = models.ForeignKey(
        ScoutOutreach,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="quiz_results",
        help_text="The link they came through, if any.",
    )
    corporation = models.ForeignKey(
        "eveonline.EveCorporation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text="The corporation it matched them with.",
    )
    activity = models.CharField(max_length=16, choices=ACTIVITY_CHOICES)
    when = models.CharField(
        max_length=200,
        help_text=(
            "Every time they picked, on their own clock, with commas between: "
            "weekday_evenings,weekend_mornings. Older results "
            "hold one of daytime, evenings, late_nights and weekends."
        ),
    )
    region = models.CharField(
        max_length=16,
        help_text=(
            "The regions whose evening is closest to those times, with commas "
            "between."
        ),
    )
    experience = models.CharField(max_length=16, choices=EXPERIENCE_CHOICES)
    size = models.CharField(max_length=16, choices=SIZE_CHOICES)
    characters = models.CharField(
        max_length=16,
        choices=CHARACTERS_CHOICES,
        blank=True,
        default="",
        db_default="",
        help_text="Only experienced pilots are asked.",
    )
    visitor = models.CharField(
        max_length=64,
        help_text="Keyed hash of the client IP, for counting people once.",
    )
    is_bot = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.activity}, {self.region} {self.when}"
