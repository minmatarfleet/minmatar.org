from django.db import models
from django.utils import timezone


class IndustrySystemCostIndex(models.Model):
    """
    Cached ESI industry cost indices per solar system.

    Populated by Celery from GET /industry/systems/ (manufacturing, reaction,
    invention and copying).
    Planner job-install costs read this table instead of calling ESI per request.
    """

    solar_system_id = models.BigIntegerField(primary_key=True)
    manufacturing = models.FloatField(default=0.0)
    reaction = models.FloatField(default=0.0)
    invention = models.FloatField(default=0.0)
    copying = models.FloatField(default=0.0)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Industry system cost index"
        verbose_name_plural = "Industry system cost indices"

    def __str__(self) -> str:
        return (
            f"system {self.solar_system_id}: "
            f"mfg={self.manufacturing:.4f} rxn={self.reaction:.4f}"
        )


class IndustrySystemCostBonus(models.Model):
    """
    Faction warfare facility pricing for a solar system.

    Upgraded FW systems discount the system-index part of every job install
    cost (-0.5 = -50%). ESI doesn't publish it, so managers keep it here; the
    planner and the structure cards read it.
    """

    solar_system_id = models.BigIntegerField(primary_key=True)
    solar_system_name = models.CharField(max_length=255, blank=True)
    system_cost_bonus = models.FloatField(
        default=0.0,
        help_text="Change to the system-index cost, as a fraction "
        "(-0.5 = -50%). Doesn't apply to facility tax or the SCC surcharge.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Industry system cost bonus"
        verbose_name_plural = "Industry system cost bonuses"

    def __str__(self) -> str:
        name = self.solar_system_name or self.solar_system_id
        return f"{name}: {self.system_cost_bonus:+.0%}"
