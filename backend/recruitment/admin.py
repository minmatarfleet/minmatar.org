from django.contrib import admin
from django.db.models import Count, Q

from recruitment.link_results import QUIZ_TARGET, link_results
from recruitment.models import (
    ForumRecruitmentPost,
    ScoutOutreach,
    ScoutOutreachClick,
)
from recruitment.scout_links import new_code, tracked_base_url


@admin.register(ForumRecruitmentPost)
class ForumRecruitmentPostAdmin(admin.ModelAdmin):
    """Corporation recruitment threads on the EVE Online forums."""

    list_display = ["corporation", "url", "title", "updated_at"]
    search_fields = ["corporation__name", "title", "url"]
    autocomplete_fields = ["corporation"]
    readonly_fields = ["linked_by", "created_at", "updated_at"]


class ScoutOutreachClickInline(admin.TabularInline):
    model = ScoutOutreachClick
    extra = 0
    can_delete = False
    fields = ["created_at", "target", "is_bot", "user_agent"]
    readonly_fields = fields
    ordering = ["-created_at"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(ScoutOutreach)
class ScoutOutreachAdmin(admin.ModelAdmin):
    """Recruitment links (scout replies and named ones) and what came of
    them. A link added here is a named one: no thread needed."""

    list_display = [
        "code",
        "name",
        "surface",
        "seat",
        "prospect",
        "visitors",
        "discordvisitor_count",
        "quiz_opened",
        "quiz_finished",
        "applied",
        "accepted",
        "created_at",
    ]
    list_filter = ["surface", "seat"]
    search_fields = ["code", "name", "prospect", "thread_url"]
    fields = [
        "name",
        "surface",
        "quiz_link",
        "matched",
        "thread_url",
        "prospect",
        "seat",
        "code",
        "created_by",
        "created_at",
    ]
    readonly_fields = [
        "quiz_link",
        "matched",
        "code",
        "created_by",
        "created_at",
    ]
    inlines = [ScoutOutreachClickInline]

    def save_model(self, request, obj, form, change):
        if not obj.code:
            obj.code = new_code()
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def get_changelist_instance(self, request):
        changelist = super().get_changelist_instance(request)
        # The page's counts in a few queries, not a few for each row.
        results = link_results(row.pk for row in changelist.result_list)
        for row in changelist.result_list:
            row.results = results[row.pk]
        return changelist

    def get_queryset(self, request):
        human = Q(clicks__is_bot=False)
        return (
            super()
            .get_queryset(request)
            .annotate(
                visitor_count=Count(
                    "clicks__visitor", filter=human, distinct=True
                ),
                discord_count=Count(
                    "clicks__visitor",
                    filter=human & Q(clicks__target="discord"),
                    distinct=True,
                ),
            )
        )

    @admin.display(description="Visitors", ordering="visitor_count")
    def visitors(self, obj):
        return obj.visitor_count

    @admin.display(description="Discord", ordering="discord_count")
    def discordvisitor_count(self, obj):
        return obj.discord_count

    def _results(self, obj) -> dict:
        if not hasattr(obj, "results"):
            obj.results = link_results([obj.pk])[obj.pk]
        return obj.results

    @admin.display(description="Quiz link")
    def quiz_link(self, obj):
        if not obj.code:
            return "Save to get the link."
        return f"{tracked_base_url(obj.code)}{QUIZ_TARGET}"

    @admin.display(description="Matched with")
    def matched(self, obj):
        if not obj.pk:
            return "-"
        matches = self._results(obj)["matches"].items()
        return ", ".join(f"{name} ({n})" for name, n in matches) or "-"

    @admin.display(description="Opened quiz")
    def quiz_opened(self, obj):
        return self._results(obj)["quiz_opened"]

    @admin.display(description="Finished quiz")
    def quiz_finished(self, obj):
        return self._results(obj)["quiz_finished"]

    @admin.display(description="Applied")
    def applied(self, obj):
        return self._results(obj)["applied"]

    @admin.display(description="Accepted")
    def accepted(self, obj):
        return self._results(obj)["accepted"]
