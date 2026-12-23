from django.contrib import admin

from applications.models import (
    AcademyGraduationReview,
    ApplicationNudge,
    AssociateRequest,
    CorporationRequirement,
    EveCorporationApplication,
)


class CorpApplicationAdmin(admin.ModelAdmin):
    """Custom admin model for EveCorporationApplication entities"""

    date_hierarchy = "created_at"
    list_display = [
        "id",
        "created_at",
        "user__username",
        "corporation_id",
        "status",
        "rejection_reason",
        "nudges_paused_until",
    ]
    list_filter = ["status", "rejection_reason"]
    search_fields = ["user__username", "corporation_id"]


admin.site.register(EveCorporationApplication, CorpApplicationAdmin)


@admin.register(CorporationRequirement)
class CorporationRequirementAdmin(admin.ModelAdmin):
    list_display = ("corporation", "kind", "who", "importance", "position")
    list_filter = ("kind", "importance")
    search_fields = ("corporation__name",)
    raw_id_fields = ("corporation", "created_by")


@admin.register(AcademyGraduationReview)
class AcademyGraduationReviewAdmin(admin.ModelAdmin):
    date_hierarchy = "created_at"
    list_display = (
        "user",
        "character_id",
        "decision",
        "reviewed_by",
        "created_at",
    )
    list_filter = ("decision",)
    search_fields = ("user__username", "character_id")
    raw_id_fields = ("user", "reviewed_by")


@admin.register(ApplicationNudge)
class ApplicationNudgeAdmin(admin.ModelAdmin):
    date_hierarchy = "created_at"
    list_display = (
        "application",
        "step",
        "quiet_since",
        "corporation_id",
        "created_at",
    )
    list_filter = ("step",)
    raw_id_fields = ("application",)


@admin.register(AssociateRequest)
class AssociateRequestAdmin(admin.ModelAdmin):
    date_hierarchy = "created_at"
    list_display = (
        "corporation_name",
        "ceo_name",
        "status",
        "status_since",
        "created_at",
    )
    list_filter = ("status", "fix_reason")
    search_fields = ("corporation_name", "ceo_name", "corporation_id")
    raw_id_fields = ("user", "ticket", "decided_by")
