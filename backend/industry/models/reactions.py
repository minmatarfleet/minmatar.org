from django.db import models


class IndustryReactionSnapshot(models.Model):
    """
    Hourly snapshot of every reaction formula priced at one alliance refinery.

    One row per refinery, with every formula's figures in ``rows`` (JSON).
    The tracker only ever reads a refinery whole (to rank its reactions and
    plan its 11 slots) and the rebuild replaces all of them at once, so a
    row per refinery keeps the hourly write to a handful of rows instead of
    upserting ~600 (refinery, formula) rows. Built by
    ``industry.helpers.reaction_profit.rebuild_reaction_snapshots`` from the
    local caches (no ESI call); ``GET /api/industry/reactions`` reads it.
    """

    location_id = models.BigIntegerField(primary_key=True)
    name = models.CharField(max_length=255)
    solar_system_id = models.BigIntegerField()
    solar_system_name = models.CharField(max_length=255)
    # tatara | athanor
    structure = models.CharField(max_length=32)
    cost_index = models.FloatField(default=0.0)
    system_cost_bonus = models.FloatField(default=0.0)
    facility_tax = models.FloatField(default=0.0)
    # Latest day of Jita history the 90-day figures end on.
    history_to = models.DateField(null=True, blank=True)
    rows = models.JSONField(default=list)
    generated_at = models.DateTimeField()

    class Meta:
        verbose_name = "Reaction snapshot"
        verbose_name_plural = "Reaction snapshots"

    def __str__(self) -> str:
        return f"{self.name}: {len(self.rows or [])} reactions"
