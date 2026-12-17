from django.contrib import admin

from battlereports.models import BattleReport


@admin.register(BattleReport)
class BattleReportAdmin(admin.ModelAdmin):
    list_display = (
        "slug",
        "title",
        "status",
        "visibility",
        "killmail_count",
        "created_by",
        "created_at",
    )
    list_filter = ("status", "visibility")
    search_fields = ("slug", "title")
    readonly_fields = ("slug", "killmails", "names", "built_at")
    raw_id_fields = ("created_by",)
