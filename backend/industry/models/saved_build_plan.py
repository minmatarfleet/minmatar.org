from django.contrib.auth.models import User
from django.db import models


class SavedBuildPlan(models.Model):
    """A build a pilot is working through, one stage at a time.

    ``work`` is what has to be done, worked out when the plan was saved
    (`industry.helpers.build_work`): what the pilot bought has to fit what
    they build, so prices that move later don't change it. Changing the plan
    works it out again. Only its pilot sees it.
    """

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="build_plans"
    )
    # What was asked for, to open the plan in the planner again:
    # type_id, quantity, decryptor, me, te and use_own of each item.
    items = models.JSONField()
    # Type ids of parts the pilot decided to build or to buy.
    build = models.JSONField(default=list)
    buy = models.JSONField(default=list)
    # The planner facility's key.
    location = models.CharField(max_length=64)
    # Eve character id of who refines; null counts with the best skills.
    refiner = models.BigIntegerField(null=True, blank=True)
    work = models.JSONField()
    # Index into work["stages"].
    stage = models.PositiveSmallIntegerField(default=0)
    stage_since = models.DateTimeField()
    # The stage's jobs: when they were started, and when the last one ends.
    jobs_started_at = models.DateTimeField(null=True, blank=True)
    jobs_ready_at = models.DateTimeField(null=True, blank=True)
    # EVE's ids of the jobs that counted for this plan, so that another plan of
    # the pilot's doesn't count them too.
    job_ids = models.JSONField(default=list)
    # Whether the pilot was told that these jobs are ready.
    pinged = models.BooleanField(default=False)
    ping_on_discord = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "finished_at"])]

    def __str__(self) -> str:
        return f"Build plan {self.pk}"
