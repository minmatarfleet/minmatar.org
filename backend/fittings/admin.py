from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import models, transaction
from django.db.models import Count, Exists, OuterRef, Subquery
from django.http import HttpResponseRedirect
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from safedelete.admin import SafeDeleteAdmin, SafeDeleteAdminFilter

from eveuniverse.models import EveType

from fittings.admin_list_views import (
    doctrines_manage_view,
    fittings_manage_view,
)
from fittings.helpers.admin_permissions import (
    index_link_perms,
    user_can_view_doctrines_admin,
    user_can_view_fittings_admin,
)
from fittings.helpers.change_request_display import (
    DOCTRINE_TYPE_LABELS,
    format_doctrine_change_request_html,
    format_doctrine_history_html,
    format_fitting_change_request_html,
    format_fitting_history_html,
)
from fittings.helpers.doctrine_changes import (
    apply_doctrine_payload,
    approve_doctrine_change_request,
    build_doctrine_payload_from_form,
    cancel_doctrine_change_request,
    change_tier_for,
    reject_doctrine_change_request,
    submit_doctrine_change_request,
)
from fittings.helpers.fitting_changes import (
    approve_fitting_change_request,
    build_fitting_payload_from_form,
    build_fitting_payload_from_instance,
    build_refit_payload,
    cancel_fitting_change_request,
    fitting_change_request_tier,
    fitting_payload_changed,
    reject_fitting_change_request,
    submit_fitting_change_request,
)
from fittings.helpers.permissions import (
    can_approve_doctrine_request,
    can_approve_fitting_request,
    can_propose_doctrine_change,
    can_propose_fitting_change,
    effective_protection_tier,
)
from fittings.known_fitting import KnownFitting
from fittings.models import (
    ChangeRequestStatus,
    EveDoctrine,
    EveDoctrineChangeRequest,
    EveDoctrineFitting,
    EveDoctrineHistory,
    EveFitting,
    EveFittingChangeRequest,
    EveFittingHistory,
    EveFittingModuleSubstitution,
    EveFittingPod,
    EveFittingRefit,
    EveFittingSkillOverride,
    ChangeRevision,
    FittingTag,
    RevisionSource,
)
from fittings.revisions import changing
from srp.models import PodReimbursementProgram

from .forms import (
    ChangeRequestReviewForm,
    EveDoctrineChangeRequestAdminForm,
    EveDoctrineForm,
    EveFittingAdminForm,
    EveFittingChangeRequestAdminForm,
    EveFittingModuleSubstitutionInlineForm,
    EveFittingRefitInlineForm,
)

_SELF_APPROVAL_WARNING = (
    "You submitted this request. Approving your own changes bypasses "
    "independent review."
)


def _mark_change_request_queued(request, redirect_url: str) -> None:
    # pylint: disable=protected-access
    request._change_request_queued = True
    request._change_request_redirect_url = redirect_url


def _mark_refit_formset_handled(formset) -> None:
    """formset.save() normally sets these for construct_change_message()."""
    formset.new_objects = []
    formset.changed_objects = []
    formset.deleted_objects = []


def _sync_refit_needs_review_only(inline_form) -> bool:
    """
    Persist needs_review immediately when that is the only change.

    Returns True if the form was handled (no change-request queue needed).
    """
    if not inline_form.instance.pk:
        return False
    if set(inline_form.changed_data) != {"needs_review"}:
        return False
    new_val = bool(inline_form.cleaned_data.get("needs_review"))
    refit = EveFittingRefit.objects.get(pk=inline_form.instance.pk)
    if refit.needs_review != new_val:
        refit.needs_review = new_val
        refit.save(update_fields=["needs_review"])
    return True


def _handle_refits_when_fitting_queued(request, formset) -> None:
    """Apply immediate needs_review toggles; warn about other skipped edits."""
    needs_review_synced = False
    other_edited = False
    for inline_form in formset.forms:
        if not inline_form.cleaned_data:
            continue
        if inline_form.cleaned_data.get("DELETE"):
            if inline_form.instance.pk:
                other_edited = True
            continue
        if _sync_refit_needs_review_only(inline_form):
            needs_review_synced = True
            continue
        if inline_form.has_changed():
            other_edited = True
    if other_edited:
        messages.warning(
            request,
            "Fitting change was queued; inline refit edits were not "
            "included. Save refit changes in a separate submit after "
            "approval.",
        )
    if needs_review_synced:
        messages.info(request, "Refit needs-review flag(s) updated.")


def _queue_refit_delete_request(
    request, fitting, inline_form, user
) -> tuple[bool, bool]:
    """Return (queued, abort). abort True if user should stop processing."""
    try:
        req = submit_fitting_change_request(
            fitting,
            change_kind="refit_delete",
            payload=build_refit_payload(inline_form.instance),
            user=user,
            refit=inline_form.instance,
        )
        if req:
            return True, False
    except (PermissionError, ValueError) as exc:
        messages.error(request, str(exc))
        return False, True
    return False, False


def _queue_refit_upsert_request(
    request, fitting, inline_form, user
) -> tuple[bool, bool]:
    """Return (queued, abort). abort True if user should stop processing."""
    refit = inline_form.instance
    eft_format = inline_form.cleaned_data.get("eft_format", refit.eft_format)
    derived_name = EveFitting.fitting_name_from_eft(eft_format)
    payload = {
        "name": derived_name
        or inline_form.cleaned_data.get("name", refit.name),
        "eft_format": eft_format,
        "description": inline_form.cleaned_data.get(
            "description", refit.description or ""
        ),
    }
    kind = "refit_update" if refit.pk else "refit_create"
    try:
        req = submit_fitting_change_request(
            fitting,
            change_kind=kind,
            payload=payload,
            user=user,
            refit=refit if refit.pk else None,
        )
        if req:
            return True, False
    except (PermissionError, ValueError) as exc:
        messages.error(request, str(exc))
        return False, True
    return False, False


def _process_refit_inline_forms(
    request, fitting, formset
) -> tuple[bool, bool, bool]:
    """
    Queue refit create/update/delete requests; sync needs_review immediately.

    Returns (queued, needs_review_synced, abort).
    """
    queued = False
    needs_review_synced = False
    for inline_form in formset.forms:
        if not inline_form.cleaned_data:
            continue
        if inline_form.cleaned_data.get("DELETE"):
            if inline_form.instance.pk:
                q, abort = _queue_refit_delete_request(
                    request, fitting, inline_form, request.user
                )
                if abort:
                    return queued, needs_review_synced, True
                queued = queued or q
            continue

        if not inline_form.has_changed():
            continue

        if _sync_refit_needs_review_only(inline_form):
            needs_review_synced = True
            continue

        q, abort = _queue_refit_upsert_request(
            request, fitting, inline_form, request.user
        )
        if abort:
            return queued, needs_review_synced, True
        queued = queued or q
    return queued, needs_review_synced, False


class RecordedAdminMixin:
    """Changes made in the Django admin are recorded with who made them."""

    def get_deleted_objects(self, objs, request):
        """Deleting here retires or files a request, so rows that refer to
        the object stay: their own delete permission doesn't matter."""
        found = super().get_deleted_objects(objs, request)
        deleted, counts, perms_needed, protected = found
        own = {self.opts.verbose_name}
        return deleted, counts, perms_needed & own, protected

    def changeform_view(self, request, *args, **kwargs):
        with changing(request.user, RevisionSource.ADMIN):
            return super().changeform_view(request, *args, **kwargs)

    def changelist_view(self, request, *args, **kwargs):
        with changing(request.user, RevisionSource.ADMIN):
            return super().changelist_view(request, *args, **kwargs)

    def delete_view(self, request, *args, **kwargs):
        with changing(request.user, RevisionSource.ADMIN):
            return super().delete_view(request, *args, **kwargs)


class ApprovalQueuedAdminMixin:  # pylint: disable=protected-access
    """Avoid false 'saved successfully' when a change is queued for approval."""

    def log_addition(self, request, obj, message):
        if getattr(request, "_change_request_queued", False):
            return
        return super().log_addition(request, obj, message)

    def log_change(self, request, obj, message):
        if getattr(request, "_change_request_queued", False):
            return
        return super().log_change(request, obj, message)

    def log_deletion(self, request, obj, object_repr):
        if getattr(request, "_change_request_queued", False):
            return
        return super().log_deletion(request, obj, object_repr)

    def response_add(self, request, obj):
        if getattr(request, "_change_request_queued", False):
            return HttpResponseRedirect(request._change_request_redirect_url)
        return super().response_add(request, obj)

    def response_change(self, request, obj):
        if getattr(request, "_change_request_queued", False):
            return HttpResponseRedirect(request._change_request_redirect_url)
        return super().response_change(request, obj)

    def response_delete(self, request, obj_display, obj_id):
        if getattr(request, "_change_request_queued", False):
            return HttpResponseRedirect(request._change_request_redirect_url)
        return super().response_delete(request, obj_display, obj_id)


class FittingTagListFilter(admin.SimpleListFilter):
    title = "tag"
    parameter_name = "fitting_tag"

    def lookups(self, request, model_admin):
        return FittingTag.choices

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(tags__slug=self.value())
        return queryset


class KnownFittingListFilter(admin.SimpleListFilter):
    title = "known key"
    parameter_name = "known_key"

    def lookups(self, request, model_admin):
        return (
            ("set", "Has known key"),
            ("unset", "No known key"),
        ) + tuple(KnownFitting.choices)

    def queryset(self, request, queryset):
        value = self.value()
        if value == "set":
            return queryset.filter(known_key__isnull=False)
        if value == "unset":
            return queryset.filter(known_key__isnull=True)
        if value:
            return queryset.filter(known_key=value)
        return queryset


class HasFittingPodsListFilter(admin.SimpleListFilter):
    title = "fitting pods"
    parameter_name = "has_fitting_pods"

    def lookups(self, request, model_admin):
        return (
            ("yes", "Yes"),
            ("no", "No"),
            ("legacy", "Legacy text only"),
        )

    def queryset(self, request, queryset):
        has_pods = EveFittingPod.objects.filter(fittings=OuterRef("pk"))
        has_legacy = models.Q(minimum_pod__gt="") | models.Q(
            recommended_pod__gt=""
        )
        if self.value() == "yes":
            return queryset.filter(Exists(has_pods))
        if self.value() == "no":
            return queryset.filter(~Exists(has_pods)).exclude(has_legacy)
        if self.value() == "legacy":
            return queryset.filter(~Exists(has_pods)).filter(has_legacy)
        return queryset


class HasRefitsListFilter(admin.SimpleListFilter):
    title = "has refits"
    parameter_name = "has_refits"

    def lookups(self, request, model_admin):
        return (
            ("yes", "Yes"),
            ("no", "No"),
        )

    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.filter(
                Exists(
                    EveFittingRefit.objects.filter(
                        base_fitting_id=OuterRef("pk")
                    )
                )
            )
        if self.value() == "no":
            return queryset.filter(
                ~Exists(
                    EveFittingRefit.objects.filter(
                        base_fitting_id=OuterRef("pk")
                    )
                )
            )
        return queryset


class HasRefitsNeedingReviewListFilter(admin.SimpleListFilter):
    title = "refits needing review"
    parameter_name = "refits_needing_review"

    def lookups(self, request, model_admin):
        return (
            ("yes", "Yes"),
            ("no", "No"),
        )

    def queryset(self, request, queryset):
        needing = EveFittingRefit.objects.filter(
            base_fitting_id=OuterRef("pk"),
            needs_review=True,
        )
        if self.value() == "yes":
            return queryset.filter(Exists(needing))
        if self.value() == "no":
            return queryset.filter(~Exists(needing))
        return queryset


class InDoctrineListFilter(admin.SimpleListFilter):
    title = "doctrine"
    parameter_name = "in_doctrine"

    def lookups(self, request, model_admin):
        return (
            ("yes", "Doctrine"),
            ("no", "No Doctrine"),
        )

    def queryset(self, request, queryset):
        in_any_doctrine = EveDoctrineFitting.objects.filter(
            fitting_id=OuterRef("pk"),
            doctrine__deleted__isnull=True,
        )
        if self.value() == "yes":
            return queryset.filter(Exists(in_any_doctrine))
        if self.value() == "no":
            return queryset.filter(~Exists(in_any_doctrine))
        return queryset


class EveFittingRefitInline(admin.StackedInline):
    model = EveFittingRefit
    form = EveFittingRefitInlineForm
    extra = 0
    show_change_link = True
    fields = (
        "name",
        "eft_format",
        "description",
        "needs_review",
        "created_at",
        "updated_at",
    )
    readonly_fields = ("name", "created_at", "updated_at")


class EveFittingModuleSubstitutionInline(admin.TabularInline):
    """Row-based seeder fallbacks: if preferred is unavailable, buy substitute."""

    model = EveFittingModuleSubstitution
    form = EveFittingModuleSubstitutionInlineForm
    extra = 1
    fields = ("preferred_module", "substitute_module", "notes")
    autocomplete_fields = ("preferred_module", "substitute_module")
    verbose_name = "module substitution"
    verbose_name_plural = (
        "Module substitutions — if preferred is unavailable, buy substitute"
    )
    ordering = ("preferred_module__name",)

    class Media:
        js = (
            "admin/js/vendor/jquery/jquery.js",
            "admin/js/vendor/select2/select2.full.js",
            "admin/js/jquery.init.js",
            "admin/js/autocomplete.js",
            "fittings/admin/module_substitution_autocomplete.js",
        )

    def get_formset(self, request, obj=None, **kwargs):
        # Stash fitting so formfield_for_foreignkey can scope autocomplete.
        request._module_sub_fitting = obj  # pylint: disable=protected-access
        BaseForm = self.form

        class FittedForm(BaseForm):
            def __init__(self, *args, **form_kwargs):
                form_kwargs["fitting"] = obj
                super().__init__(*args, **form_kwargs)

        kwargs["form"] = FittedForm
        return super().get_formset(request, obj, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        formfield = super().formfield_for_foreignkey(
            db_field, request, **kwargs
        )
        if db_field.name in ("preferred_module", "substitute_module"):
            fitting = getattr(request, "_module_sub_fitting", None)
            if fitting is not None and formfield is not None:
                formfield.widget.attrs["data-fitting-id"] = str(fitting.pk)
        return formfield


class EveFittingSkillOverrideInline(admin.TabularInline):
    """Corrections to the computed skill requirements (rarely needed)."""

    model = EveFittingSkillOverride
    extra = 0
    fields = ("skill", "action", "tier", "level", "note", "updated_by")
    readonly_fields = ("updated_by",)
    autocomplete_fields = ("skill",)
    verbose_name = "skill correction"
    verbose_name_plural = (
        "Skill corrections — only when a computed requirement above is wrong"
    )


REQUIREMENT_TIER_LABELS = {
    "required": "Required",
    "core": "Core",
    "optimal": "Optimal",
}


def render_skill_requirements(fitting) -> str:
    """The computed requirement table for the fitting admin page."""
    # pylint: disable=import-outside-toplevel
    from capabilities.models import (
        CharacterFittingReadiness,
        FittingRequirementSet,
    )

    rs = (
        FittingRequirementSet.objects.filter(fitting=fitting, is_current=True)
        .order_by("-pk")
        .first()
    )
    if rs is None:
        return format_html(
            "<p>Not computed yet. Requirements are computed for fittings in a "
            "doctrine, a few seconds after they change.</p>"
        )
    readiness = CharacterFittingReadiness.objects.filter(fitting=fitting)
    counts = {
        "unlocked": readiness.filter(unlocked=True).count(),
        "hard": readiness.filter(hard_ready=True).count(),
        "core": readiness.filter(core_ready=True).count(),
    }
    order = {"required": 0, "core": 1, "optimal": 2}
    rows = sorted(
        rs.rows.all(), key=lambda r: (order[r.tier], r.bucket, r.skill_name)
    )
    body = []
    for r in rows:
        flag = ""
        if (
            r.proven_meeting_core is not None
            and r.proven_meeting_core < 0.7
            and r.core_level > r.required_level
        ):
            flag = format_html(
                ' <strong title="Fewer than 70% of pilots who fly this hull '
                'meet this level">⚑ {}%</strong>',
                round(100 * r.proven_meeting_core),
            )
        required = max(r.required_level, r.fit_level)
        body.append(
            format_html(
                "<tr><td>{}</td><td>{}{}</td><td>{}</td><td>{}</td><td>{}</td>"
                "<td>{}</td><td>{}</td><td>{}</td></tr>",
                REQUIREMENT_TIER_LABELS[r.tier],
                r.skill_name,
                flag,
                required or "–",
                r.core_level or "–",
                r.optimal_level or "–",
                r.bucket or "–",
                ", ".join(
                    f"{tier}: {'+'.join(src)}"
                    for tier, src in sorted(r.sources.items())
                ),
                ("changed by doctrine team. " if r.overridden else "")
                + (r.reason or ""),
            )
        )
    summary = format_html(
        "<p><strong>{}</strong> ({}){}. Tank: {}. Ready now: {} unlocked, "
        "{} can fly it, {} core-ready characters. Proven pilots used for "
        "calibration: {}. SDE build {}.</p>",
        rs.capability,
        (
            "set on this fitting"
            if rs.capability_source == "override"
            else "automatic"
        ),
        ", strategic: Doctrine-ready needs core" if rs.strategic else "",
        ", ".join(rs.tank_layers) or "–",
        counts["unlocked"],
        counts["hard"],
        counts["core"],
        rs.proven_pilots,
        rs.sde_build,
    )
    header = format_html(
        "<tr><th>Tier</th><th>Skill</th><th>Required</th><th>Core</th>"
        "<th>Optimal</th><th>Bucket</th><th>Source</th><th>Why</th></tr>"
    )
    return format_html(
        '{}<table class="capability-requirements">{}{}</table>',
        summary,
        header,
        mark_safe("".join(str(b) for b in body)),  # each row is format_html
    )


@admin.register(EveFitting)
class EveFittingAdmin(
    RecordedAdminMixin, ApprovalQueuedAdminMixin, SafeDeleteAdmin
):
    """Admin for EveFitting. Ship and display name are inferred from EFT."""

    form = EveFittingAdminForm
    field_to_highlight = "name"

    filter_horizontal = ("pods",)
    list_display = (
        "highlight_deleted_field",
        "ship_name",
        "known_key",
        "fleet_role",
        "pod_count",
        "refit_count",
        "substitution_count",
        "description",
        "deleted",
    )
    search_fields = ("name", "description", "aliases", "known_key")
    list_filter = (
        SafeDeleteAdminFilter,
        HasFittingPodsListFilter,
        HasRefitsListFilter,
        HasRefitsNeedingReviewListFilter,
        InDoctrineListFilter,
        FittingTagListFilter,
        KnownFittingListFilter,
        "fleet_role",
    )
    list_per_page = 50
    ordering = ("name",)
    readonly_fields = (
        "name",
        "ship_id",
        "latest_version",
        "created_at",
        "updated_at",
        "protection_tier_display",
        "skill_requirements_panel",
    )
    fieldsets = (
        (
            "Fitting",
            {
                "description": (
                    "Name matches the EFT header ([ShipName, Fitting name]) "
                    "and cannot be edited separately."
                ),
                "fields": (
                    "name",
                    "ship_id",
                    "latest_version",
                    "protection_tier_display",
                    "created_at",
                    "updated_at",
                ),
            },
        ),
        (
            "EFT & description",
            {
                "fields": ("eft_format", "description", "tags"),
            },
        ),
        (
            "Aliases",
            {
                "description": (
                    "Used when resolving contracts and search; not shown on the public "
                    "fitting name."
                ),
                "fields": ("aliases",),
            },
        ),
        (
            "Known key",
            {
                "description": (
                    "Stable catalog meaning for guides and app features. "
                    "Type to search by fit name or key (e.g. eni-blaster). "
                    "Saved immediately (not versioned with EFT changes)."
                ),
                "fields": ("known_key",),
            },
        ),
        (
            "Fleet role guide",
            {
                "description": (
                    "The Fleet Roles guide whose ship card for this hull "
                    "opens this fit (View fitting, View skill plan). One fit "
                    "per hull in each role. Saved immediately (not versioned "
                    "with EFT changes)."
                ),
                "fields": ("fleet_role",),
            },
        ),
        (
            "Pods & refits",
            {
                "description": (
                    "Link EveFittingPod loadouts and manage refit variants on "
                    "this fitting. Legacy text pod fields remain for reference."
                ),
                "fields": ("pods", "minimum_pod", "recommended_pod"),
            },
        ),
        (
            "Fleet job & skill requirements",
            {
                "description": (
                    "Computed automatically from the fit, the SDE and the "
                    "pilots who fly it. Nothing to do here unless something "
                    "is wrong: then set the job, or add a skill correction "
                    "below. Both save immediately and are kept in the "
                    "fitting history."
                ),
                "fields": ("capability", "skill_requirements_panel"),
            },
        ),
    )
    inlines = (
        EveFittingModuleSubstitutionInline,
        EveFittingSkillOverrideInline,
        EveFittingRefitInline,
    )

    @admin.display(description="Skill requirements")
    def skill_requirements_panel(self, obj):
        if not obj or not obj.pk:
            return "—"
        return render_skill_requirements(obj)

    def changelist_view(self, request, extra_context=None):
        return HttpResponseRedirect(reverse("admin:fittings_manage_fittings"))

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        ship_sq = EveType.objects.filter(pk=OuterRef("ship_id")).values(
            "name"
        )[:1]
        return qs.annotate(
            _pod_count=Count("pods", distinct=True),
            _refit_count=Count("refits", distinct=True),
            _refits_needing_review=Count(
                "refits",
                filter=models.Q(refits__needs_review=True),
                distinct=True,
            ),
            _substitution_count=Count("module_substitutions", distinct=True),
            _ship_name=Subquery(ship_sq),
        )

    @admin.display(description="Ship", ordering="_ship_name")
    def ship_name(self, obj):
        return getattr(obj, "_ship_name", None) or "—"

    @admin.display(description="Refits", ordering="_refit_count")
    def refit_count(self, obj):
        total = getattr(obj, "_refit_count", 0)
        needing = getattr(obj, "_refits_needing_review", 0)
        if needing:
            return f"{total} ({needing} review)"
        return total

    @admin.display(description="Subs", ordering="_substitution_count")
    def substitution_count(self, obj):
        return getattr(obj, "_substitution_count", 0)

    @admin.display(description="Pods", ordering="_pod_count")
    def pod_count(self, obj):
        return getattr(obj, "_pod_count", 0)

    @admin.display(description="Protection tier")
    def protection_tier_display(self, obj):
        if not obj.pk:
            return "—"
        tier = fitting_change_request_tier(obj)
        linked = effective_protection_tier(obj)
        if linked:
            return tier
        return f"{tier} (no doctrine link)"

    def _prepare_fitting_from_form(self, obj, form):
        eft_format = form.cleaned_data.get("eft_format") or getattr(
            obj, "eft_format", ""
        )
        if eft_format and eft_format.strip():
            derived_name = EveFitting.fitting_name_from_eft(eft_format)
            if derived_name:
                obj.name = derived_name
            ship_name = EveFitting.ship_name_from_eft(eft_format)
            if ship_name:
                eve_type = EveType.objects.filter(name=ship_name).first()
                if eve_type is not None:
                    obj.ship_id = eve_type.id

    def save_model(self, request, obj, form, change):
        self._prepare_fitting_from_form(obj, form)

        if not change:
            obj.description = obj.description or ""
            if not obj.name:
                messages.error(
                    request,
                    "Could not derive a fitting name from the EFT header.",
                )
                return
            if not obj.ship_id:
                messages.error(
                    request,
                    "Could not resolve ship type from the EFT header.",
                )
                return
            payload = build_fitting_payload_from_form(form)
            try:
                with transaction.atomic():
                    super().save_model(request, obj, form, change)
                    # Hold soft-deleted until create is approved.
                    EveFitting.objects.get(pk=obj.pk).delete()
                    req = submit_fitting_change_request(
                        obj,
                        change_kind="fitting_create",
                        payload=payload,
                        user=request.user,
                    )
            except (PermissionError, ValueError) as exc:
                messages.error(request, str(exc))
                return

            if req:
                url = reverse(
                    "admin:fittings_evefittingchangerequest_change",
                    args=[req.pk],
                )
                messages.warning(
                    request,
                    format_html(
                        "New fitting submitted for approval "
                        "(not live until approved). "
                        '<a href="{}">View request</a>.',
                        url,
                    ),
                )
                _mark_change_request_queued(request, url)
            return

        original = EveFitting.objects.get(pk=obj.pk)
        known_key_updated = self._sync_unversioned(
            request, original, obj, form
        )
        payload = build_fitting_payload_from_form(form, original)

        if not fitting_payload_changed(original, payload):
            # Legacy rows may have name ≠ EFT header; sync without approval.
            if obj.name and obj.name != original.name:
                original.name = obj.name
                original.save(update_fields=["name"])
                messages.info(
                    request,
                    f"Fitting name updated to match EFT: {obj.name}",
                )
                return
            if known_key_updated:
                messages.info(request, "Fitting catalog keys updated.")
                return
            # Inlines (module substitutions, etc.) still save via save_formset.
            return

        try:
            req = submit_fitting_change_request(
                obj,
                change_kind="fitting_versioned",
                payload=payload,
                user=request.user,
            )
        except (PermissionError, ValueError) as exc:
            messages.error(request, str(exc))
            return

        if req:
            url = reverse(
                "admin:fittings_evefittingchangerequest_change",
                args=[req.pk],
            )
            messages.warning(
                request,
                format_html(
                    "Fitting change submitted for approval. "
                    '<a href="{}">View request</a>.',
                    url,
                ),
            )
            _mark_change_request_queued(request, url)

    def _sync_unversioned(self, request, original, obj, form) -> bool:
        """Save fields that skip the approval queue. True if a catalog key changed."""
        # save_related compares against this to version requirement edits.
        request._requirement_snapshot = (  # pylint: disable=protected-access
            original.capability,
            original.skill_override_snapshot(),
        )
        if self._sync_capability(original, obj, form):
            messages.info(request, "Fleet job updated.")
        known_key = self._sync_known_key(original, obj, form)
        fleet_role = self._sync_fleet_role(original, obj, form)
        return known_key or fleet_role

    @staticmethod
    def _sync_fleet_role(original, obj, form) -> bool:
        """Persist the fleet role guide immediately, like known_key."""
        if "fleet_role" not in form.cleaned_data:
            return False
        new = form.cleaned_data.get("fleet_role") or None
        if (original.fleet_role or None) == new:
            return False
        original.fleet_role = new
        original.save(update_fields=["fleet_role"])
        obj.fleet_role = new
        return True

    @staticmethod
    def _sync_capability(original, obj, form) -> bool:
        """Persist the fleet job immediately, like known_key."""
        if "capability" not in form.cleaned_data:
            return False
        new = form.cleaned_data.get("capability") or ""
        if (original.capability or "") == new:
            return False
        original.capability = new
        original.save(update_fields=["capability"])
        obj.capability = new
        return True

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        snapshot = getattr(request, "_requirement_snapshot", None)
        if not change or snapshot is None:
            return
        fitting = EveFitting.all_objects.get(pk=form.instance.pk)
        old_capability, old_overrides = snapshot
        if (
            fitting.capability != old_capability
            or fitting.skill_override_snapshot() != old_overrides
        ):
            fitting.record_requirement_change(old_capability, old_overrides)

    @staticmethod
    def _sync_known_key(original, obj, form) -> bool:
        """Persist known_key immediately; it is not part of versioned EFT payloads."""
        if "known_key" not in form.cleaned_data:
            return False
        new_key = form.cleaned_data.get("known_key") or None
        if (original.known_key or None) == new_key:
            return False
        original.known_key = new_key
        original.save(update_fields=["known_key"])
        obj.known_key = new_key
        return True

    def delete_model(self, request, obj):
        payload = build_fitting_payload_from_instance(obj)
        try:
            req = submit_fitting_change_request(
                obj,
                change_kind="fitting_delete",
                payload=payload,
                user=request.user,
            )
        except (PermissionError, ValueError) as exc:
            messages.error(request, str(exc))
            return

        if req:
            url = reverse(
                "admin:fittings_evefittingchangerequest_change",
                args=[req.pk],
            )
            messages.warning(
                request,
                format_html(
                    "Fitting delete submitted for approval "
                    "(fitting still live). "
                    '<a href="{}">View request</a>.',
                    url,
                ),
            )
            _mark_change_request_queued(request, url)

    def delete_queryset(self, request, queryset):
        queued = 0
        for obj in queryset:
            payload = build_fitting_payload_from_instance(obj)
            try:
                req = submit_fitting_change_request(
                    obj,
                    change_kind="fitting_delete",
                    payload=payload,
                    user=request.user,
                )
            except (PermissionError, ValueError) as exc:
                messages.error(request, str(exc))
                return
            if req:
                queued += 1
        if queued:
            messages.warning(
                request,
                f"{queued} fitting delete request(s) submitted for approval "
                "(fittings still live).",
            )

    def save_formset(self, request, form, formset, change):
        if formset.model is EveFittingSkillOverride:
            for inline_form in formset.forms:
                if inline_form.has_changed():
                    inline_form.instance.updated_by = request.user
            return super().save_formset(request, form, formset, change)
        if formset.model is not EveFittingRefit:
            return super().save_formset(request, form, formset, change)

        if getattr(request, "_change_request_queued", False):
            _handle_refits_when_fitting_queued(request, formset)
            _mark_refit_formset_handled(formset)
            return

        fitting = form.instance
        if not fitting.pk:
            super().save_formset(request, form, formset, change)
            return

        queued, needs_review_synced, abort = _process_refit_inline_forms(
            request, fitting, formset
        )
        _mark_refit_formset_handled(formset)
        if abort:
            return
        if queued:
            messages.warning(
                request,
                "Refit change(s) submitted for approval (live refits unchanged).",
            )
        elif needs_review_synced:
            messages.info(request, "Refit needs-review flag(s) updated.")


EveFittingAdmin.highlight_deleted_field.short_description = "Name"


@admin.register(EveFittingHistory)
class EveFittingHistoryAdmin(admin.ModelAdmin):
    """Read-only audit of previous fitting versions."""

    list_display = (
        "fitting",
        "version_display",
        "name",
        "created_at",
    )
    list_filter = ("fitting",)
    search_fields = ("name", "superseded_version_id", "fitting__name")
    raw_id_fields = ("fitting",)
    ordering = ("-created_at",)
    readonly_fields = (
        "fitting",
        "version_display",
        "name",
        "created_at",
        "snapshot_display",
    )
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "fitting",
                    "version_display",
                    "name",
                    "created_at",
                ),
            },
        ),
        ("Snapshot", {"fields": ("snapshot_display",)}),
    )

    @admin.display(description="Superseded version")
    def version_display(self, obj):
        version_id = obj.superseded_version_id or "—"
        if len(version_id) <= 12:
            return version_id
        return format_html(
            '<span title="{}">{}…</span>',
            version_id,
            version_id[:12],
        )

    @admin.display(description="Snapshot")
    def snapshot_display(self, obj):
        if obj is None:
            return "—"
        return format_fitting_history_html(obj)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ChangeRequestAdminMixin:
    """Approve / reject / cancel actions for change request admins."""

    def changelist_view(self, request, extra_context=None):
        if "status" not in request.GET and "status__exact" not in request.GET:
            q = request.GET.copy()
            q["status__exact"] = ChangeRequestStatus.PENDING
            return HttpResponseRedirect(f"{request.path}?{q.urlencode()}")
        return super().changelist_view(request, extra_context)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        self.request = request
        return super().change_view(request, object_id, form_url, extra_context)

    def _review_action_choices(
        self, user, change_request
    ) -> list[tuple[str, str]]:
        choices = [
            (ChangeRequestReviewForm.REVIEW_ACTION_NONE, "— No action —")
        ]
        if self._user_can_review_request(user, change_request):
            choices.append(
                (ChangeRequestReviewForm.REVIEW_ACTION_APPROVE, "Approve")
            )
            choices.append(
                (ChangeRequestReviewForm.REVIEW_ACTION_REJECT, "Reject")
            )
        if self._user_can_cancel_request(user, change_request):
            choices.append(
                (
                    ChangeRequestReviewForm.REVIEW_ACTION_CANCEL,
                    "Cancel request",
                )
            )
        return choices

    def get_form(self, request, obj=None, change=False, **kwargs):
        base_form = kwargs.get("form", self.form)
        model_admin = self

        class RequestForm(base_form):
            def __init__(self, *args, **form_kwargs):
                super().__init__(*args, **form_kwargs)
                instance = self.instance
                if (
                    instance.pk
                    and instance.status == ChangeRequestStatus.PENDING
                ):
                    self.fields["review_action"].choices = (
                        model_admin._review_action_choices(
                            request.user, instance
                        )
                    )
                    if model_admin._is_self_approval(request.user, instance):
                        self.fields["review_action"].help_text = (
                            f"{_SELF_APPROVAL_WARNING} Choose Approve and "
                            "click Save to continue."
                        )
                else:
                    self.fields["review_action"].widget = forms.HiddenInput()
                    self.fields["review_action"].required = False

        kwargs["form"] = RequestForm
        return super().get_form(request, obj, change=change, **kwargs)

    def get_fieldsets(self, request, obj=None):
        review_fields = [
            "review_action",
            "submitted_by",
            "submitted_via",
            "submitted_at",
            "reviewed_by",
            "reviewed_at",
        ]
        if not obj or obj.status != ChangeRequestStatus.PENDING:
            review_fields = [
                field for field in review_fields if field != "review_action"
            ]
        entity_fields = self._change_request_entity_fields()
        return (
            (None, {"fields": entity_fields}),
            (
                "Proposed changes",
                {
                    "fields": ("payload_display",),
                    "description": (
                        "Review what will change if this request is approved."
                    ),
                },
            ),
            ("Review", {"fields": tuple(review_fields)}),
        )

    def _change_request_entity_fields(self) -> tuple[str, ...]:
        raise NotImplementedError

    def save_model(self, request, obj, form, change):
        action = form.cleaned_data.get("review_action", "")
        if not action:
            return
        try:
            self._process_review_action(request, obj, action)
        except (PermissionDenied, ValueError) as exc:
            messages.error(request, str(exc))
            return
        if action == ChangeRequestReviewForm.REVIEW_ACTION_APPROVE:
            messages.success(request, "Change request approved.")
            if self._is_self_approval(request.user, obj):
                messages.warning(request, _SELF_APPROVAL_WARNING)
        elif action == ChangeRequestReviewForm.REVIEW_ACTION_REJECT:
            messages.success(request, "Change request rejected.")
        elif action == ChangeRequestReviewForm.REVIEW_ACTION_CANCEL:
            messages.success(request, "Change request cancelled.")

    def _process_review_action(self, request, change_request, action: str):
        if change_request.status != ChangeRequestStatus.PENDING:
            raise ValueError("Only pending requests can be updated.")
        if action == ChangeRequestReviewForm.REVIEW_ACTION_APPROVE:
            self._approve_change_request(request, change_request)
        elif action == ChangeRequestReviewForm.REVIEW_ACTION_REJECT:
            self._reject_change_request(request, change_request)
        elif action == ChangeRequestReviewForm.REVIEW_ACTION_CANCEL:
            self._cancel_change_request(request, change_request)
        else:
            raise ValueError(f"Unknown review action: {action}")

    def response_change(self, request, obj):
        if request.POST.get("review_action"):
            return HttpResponseRedirect(request.path)
        return super().response_change(request, obj)

    def _user_has_approve_permission(self, user, change_request) -> bool:
        tier = change_request.tier
        if isinstance(change_request, EveDoctrineChangeRequest):
            return can_approve_doctrine_request(user, tier)
        return can_approve_fitting_request(user, tier)

    def _user_can_self_approve(self, user, change_request) -> bool:
        if change_request.submitted_by_id != user.id:
            return False
        tier = change_request.tier
        if isinstance(change_request, EveDoctrineChangeRequest):
            return can_propose_doctrine_change(user, tier)
        return can_propose_fitting_change(user, tier)

    def _is_self_approval(self, user, change_request) -> bool:
        return change_request.submitted_by_id == user.id

    def _user_can_review_request(self, user, change_request) -> bool:
        return self._user_has_approve_permission(
            user, change_request
        ) or self._user_can_self_approve(user, change_request)

    def _user_can_cancel_request(self, user, change_request) -> bool:
        return user.is_superuser or change_request.submitted_by_id == user.id

    def _approve_change_request(self, request, change_request):
        self._check_approve(request, change_request)
        if isinstance(change_request, EveDoctrineChangeRequest):
            approve_doctrine_change_request(change_request, request.user)
        else:
            approve_fitting_change_request(change_request, request.user)

    def _reject_change_request(
        self, request, change_request, review_note: str = ""
    ):
        self._check_approve(request, change_request)
        if isinstance(change_request, EveDoctrineChangeRequest):
            reject_doctrine_change_request(
                change_request, request.user, review_note=review_note
            )
        else:
            reject_fitting_change_request(
                change_request, request.user, review_note=review_note
            )

    def _cancel_change_request(self, request, change_request):
        if not self._user_can_cancel_request(request.user, change_request):
            raise PermissionDenied(
                "You can only cancel your own pending requests."
            )
        if isinstance(change_request, EveDoctrineChangeRequest):
            cancel_doctrine_change_request(change_request, request.user)
        else:
            cancel_fitting_change_request(change_request, request.user)

    @admin.display(description="Proposed changes")
    def payload_display(self, obj):
        if obj is None:
            return "—"
        if isinstance(obj, EveDoctrineChangeRequest):
            return format_doctrine_change_request_html(obj)
        return format_fitting_change_request_html(obj)

    def _check_approve(self, request, change_request):
        if self._user_can_review_request(request.user, change_request):
            return
        if isinstance(change_request, EveDoctrineChangeRequest):
            raise PermissionDenied(
                "You cannot approve this doctrine change request."
            )
        raise PermissionDenied(
            "You cannot approve this fitting change request."
        )

    @admin.action(description="Approve selected pending requests")
    def approve_requests(self, request, queryset):
        pending = queryset.filter(status=ChangeRequestStatus.PENDING)
        count = 0
        self_approved = 0
        for change_request in pending:
            try:
                self._check_approve(request, change_request)
                if isinstance(change_request, EveDoctrineChangeRequest):
                    approve_doctrine_change_request(
                        change_request, request.user
                    )
                else:
                    approve_fitting_change_request(
                        change_request, request.user
                    )
                count += 1
                if self._is_self_approval(request.user, change_request):
                    self_approved += 1
            except (PermissionDenied, ValueError) as exc:
                messages.error(request, str(exc))
                return
        messages.success(request, f"Approved {count} request(s).")
        if self_approved:
            messages.warning(
                request,
                f"Approved {self_approved} of your own request(s). "
                f"{_SELF_APPROVAL_WARNING}",
            )

    @admin.action(description="Reject selected pending requests")
    def reject_requests(self, request, queryset):
        pending = queryset.filter(status=ChangeRequestStatus.PENDING)
        count = 0
        for change_request in pending:
            try:
                self._check_approve(request, change_request)
                if isinstance(change_request, EveDoctrineChangeRequest):
                    reject_doctrine_change_request(
                        change_request, request.user
                    )
                else:
                    reject_fitting_change_request(change_request, request.user)
                count += 1
            except (PermissionDenied, ValueError) as exc:
                messages.error(request, str(exc))
                return
        messages.success(request, f"Rejected {count} request(s).")

    @admin.action(
        description="Cancel selected pending requests (submitter or superuser)"
    )
    def cancel_requests(self, request, queryset):
        pending = queryset.filter(status=ChangeRequestStatus.PENDING)
        count = 0
        for change_request in pending:
            if not (
                request.user.is_superuser
                or change_request.submitted_by_id == request.user.id
            ):
                messages.error(
                    request,
                    "You can only cancel your own pending requests.",
                )
                return
            try:
                if isinstance(change_request, EveDoctrineChangeRequest):
                    cancel_doctrine_change_request(
                        change_request, request.user
                    )
                else:
                    cancel_fitting_change_request(change_request, request.user)
                count += 1
            except ValueError as exc:
                messages.error(request, str(exc))
                return
        messages.success(request, f"Cancelled {count} request(s).")


@admin.register(EveDoctrineChangeRequest)
class EveDoctrineChangeRequestAdmin(ChangeRequestAdminMixin, admin.ModelAdmin):
    form = EveDoctrineChangeRequestAdminForm
    list_display = (
        "doctrine",
        "tier",
        "status",
        "submitted_by",
        "submitted_via",
        "submitted_at",
        "reviewed_by",
    )
    list_filter = ("status", "tier", "submitted_via")
    search_fields = ("doctrine__name", "submitted_by__username")
    readonly_fields = (
        "doctrine",
        "tier",
        "status",
        "change_kind",
        "payload_display",
        "submitted_by",
        "submitted_via",
        "submitted_at",
        "reviewed_by",
        "reviewed_at",
    )
    actions = ["approve_requests", "reject_requests", "cancel_requests"]

    def _change_request_entity_fields(self):
        return ("doctrine", "tier", "status", "change_kind")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_staff

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(EveFittingChangeRequest)
class EveFittingChangeRequestAdmin(ChangeRequestAdminMixin, admin.ModelAdmin):
    form = EveFittingChangeRequestAdminForm
    list_display = (
        "fitting",
        "change_kind",
        "tier",
        "status",
        "submitted_by",
        "submitted_via",
        "submitted_at",
    )
    list_filter = ("status", "tier", "change_kind", "submitted_via")
    search_fields = ("fitting__name", "submitted_by__username")
    readonly_fields = (
        "fitting",
        "refit",
        "tier",
        "status",
        "change_kind",
        "payload_display",
        "submitted_by",
        "submitted_via",
        "submitted_at",
        "reviewed_by",
        "reviewed_at",
    )
    actions = ["approve_requests", "reject_requests", "cancel_requests"]

    def _change_request_entity_fields(self):
        return ("fitting", "refit", "tier", "status", "change_kind")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_staff


@admin.register(ChangeRevision)
class ChangeRevisionAdmin(admin.ModelAdmin):
    """The change history of fittings and doctrines, to read only."""

    list_display = (
        "created_at",
        "kind",
        "name",
        "number",
        "source",
        "actor_name",
        "proposed_by_name",
        "changes",
    )
    list_filter = ("kind", "source")
    search_fields = ("name", "actor_name", "proposed_by_name", "note")
    ordering = ("-created_at", "-id")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EveDoctrineHistory)
class EveDoctrineHistoryAdmin(admin.ModelAdmin):
    list_display = (
        "doctrine",
        "version_display",
        "name",
        "type_display",
        "created_at",
    )
    list_filter = ("doctrine", "type")
    search_fields = ("name", "doctrine__name")
    raw_id_fields = ("doctrine",)
    ordering = ("-created_at",)
    readonly_fields = (
        "doctrine",
        "version_display",
        "name",
        "type_display",
        "created_at",
        "snapshot_display",
    )
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "doctrine",
                    "version_display",
                    "name",
                    "type_display",
                    "created_at",
                ),
            },
        ),
        ("Snapshot", {"fields": ("snapshot_display",)}),
    )

    @admin.display(description="Superseded version")
    def version_display(self, obj):
        version_id = obj.superseded_version_id or "—"
        if len(version_id) <= 12:
            return version_id
        return format_html(
            '<span title="{}">{}…</span>',
            version_id,
            version_id[:12],
        )

    @admin.display(description="Type")
    def type_display(self, obj):
        return DOCTRINE_TYPE_LABELS.get(obj.type, obj.type or "—")

    @admin.display(description="Snapshot")
    def snapshot_display(self, obj):
        if obj is None:
            return "—"
        return format_doctrine_history_html(obj)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EveDoctrine)
class EveDoctrineAdmin(
    RecordedAdminMixin, ApprovalQueuedAdminMixin, SafeDeleteAdmin
):
    """
    Custom admin to make editing doctrines easier
    """

    form = EveDoctrineForm
    list_display = ("name", "type", "deleted", "description")
    search_fields = ("name", "type", "description")
    ordering = ("name",)

    def changelist_view(self, request, extra_context=None):
        return HttpResponseRedirect(reverse("admin:fittings_manage_doctrines"))

    def save_related(self, request, form, formsets, change):
        # Fittings and locations are applied from the doctrine payload
        # (immediately, or when a change request is approved). The admin
        # form factory still lists `locations`, so the default save_m2m()
        # would write that relation here and 500 when the row has no id.
        for formset in formsets:
            self.save_formset(request, form, formset, change=change)

    def save_model(self, request, obj, form, change):
        payload = build_doctrine_payload_from_form(form.cleaned_data)

        if not change:
            tier = change_tier_for(obj, payload)
            if tier is None:
                if not obj.pk:
                    obj.save()
                apply_doctrine_payload(obj, payload)
                return
            try:
                req = submit_doctrine_change_request(
                    obj,
                    payload,
                    request.user,
                    ensure_doctrine_row=True,
                )
            except (PermissionError, ValueError) as exc:
                messages.error(request, str(exc))
                return
            if req:
                url = reverse(
                    "admin:fittings_evedoctrinechangerequest_change",
                    args=[req.pk],
                )
                messages.warning(
                    request,
                    format_html(
                        "Doctrine submitted for approval. "
                        '<a href="{}">View request</a>.',
                        url,
                    ),
                )
                _mark_change_request_queued(request, url)
            return

        tier = change_tier_for(obj, payload)
        if tier is None:
            apply_doctrine_payload(obj, payload)
            return

        try:
            req = submit_doctrine_change_request(obj, payload, request.user)
        except (PermissionError, ValueError) as exc:
            messages.error(request, str(exc))
            return
        if req:
            url = reverse(
                "admin:fittings_evedoctrinechangerequest_change",
                args=[req.pk],
            )
            messages.warning(
                request,
                format_html(
                    "Doctrine change submitted for approval. "
                    '<a href="{}">View request</a>.',
                    url,
                ),
            )
            _mark_change_request_queued(request, url)


class HasFittingsPodFilter(admin.SimpleListFilter):
    title = "has fittings"
    parameter_name = "has_fittings"

    def lookups(self, request, model_admin):
        return (("yes", "Yes"), ("no", "No"))

    def queryset(self, request, queryset):
        has_fittings = EveFitting.objects.filter(pods=OuterRef("pk"))
        if self.value() == "yes":
            return queryset.filter(Exists(has_fittings))
        if self.value() == "no":
            return queryset.filter(~Exists(has_fittings))
        return queryset


class HasEscapeFrigatesPodFilter(admin.SimpleListFilter):
    title = "has escape frigates"
    parameter_name = "has_escape_frigates"

    def lookups(self, request, model_admin):
        return (("yes", "Yes"), ("no", "No"))

    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.filter(
                escape_frigate_fittings__isnull=False
            ).distinct()
        if self.value() == "no":
            return queryset.filter(escape_frigate_fittings__isnull=True)
        return queryset


@admin.register(EveFittingPod)
class EveFittingPodAdmin(RecordedAdminMixin, SafeDeleteAdmin):
    list_display = (
        "highlight_deleted_field",
        "name",
        "priority",
        "fitting_count",
        "escape_frigate_count",
        "current_srp_value",
        "deleted",
    )
    search_fields = ("name", "description", "pod_format")
    list_filter = (
        SafeDeleteAdminFilter,
        HasFittingsPodFilter,
        HasEscapeFrigatesPodFilter,
    )
    filter_horizontal = ("escape_frigate_fittings",)
    readonly_fields = ("linked_fittings", "current_srp_value")
    fields = (
        "name",
        "priority",
        "description",
        "pod_format",
        "escape_frigate_fittings",
        "linked_fittings",
        "current_srp_value",
    )

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.annotate(
            _fitting_count=Count("fittings", distinct=True),
            _escape_frigate_count=Count(
                "escape_frigate_fittings", distinct=True
            ),
        )

    @admin.display(description="Fittings", ordering="_fitting_count")
    def fitting_count(self, obj):
        return getattr(obj, "_fitting_count", 0)

    @admin.display(
        description="Escape frigates", ordering="_escape_frigate_count"
    )
    def escape_frigate_count(self, obj):
        return getattr(obj, "_escape_frigate_count", 0)

    @admin.display(description="Linked fittings")
    def linked_fittings(self, obj):
        if not obj.pk:
            return "Save pod first."
        names = obj.fittings.order_by("name").values_list("name", flat=True)
        if not names:
            return "None"
        return format_html("<br>".join(names))

    @admin.display(description="Current SRP value")
    def current_srp_value(self, obj):
        if not obj.pk:
            return None
        program = (
            PodReimbursementProgram.objects.filter(fitting_pod=obj)
            .order_by("-id")
            .first()
        )
        if not program:
            return None
        latest = program.amounts.order_by("-created_at", "-id").first()
        return latest.srp_value if latest else None

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "escape_frigate_fittings":
            kwargs["queryset"] = EveFitting.objects.filter(
                tags__slug=FittingTag.ESCAPE_FRIGATE
            )
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def changelist_view(self, request, extra_context=None):
        return HttpResponseRedirect(reverse("admin:fittings_manage_fittings"))


FITTINGS_HIDDEN_ADMIN_MODELS = {
    "evefitting",
    "evedoctrine",
    "evefittingpod",
}

FITTINGS_EXTRA_INDEX_LINKS = [
    {
        "name": "Fittings",
        "admin_url": "admin:fittings_manage_fittings",
        "can_view": user_can_view_fittings_admin,
    },
    {
        "name": "Doctrines",
        "admin_url": "admin:fittings_manage_doctrines",
        "can_view": user_can_view_doctrines_admin,
    },
]

_FITTINGS_ADMIN_PATCHED_ATTR = "fittings_admin_patched"


def _build_fittings_index_models(
    model_entries: list[dict], request
) -> list[dict]:
    visible = [
        model
        for model in model_entries
        if model.get("object_name", "").lower()
        not in FITTINGS_HIDDEN_ADMIN_MODELS
    ]
    for extra in FITTINGS_EXTRA_INDEX_LINKS:
        can_view = extra["can_view"](request.user)
        visible.insert(
            0,
            {
                "name": extra["name"],
                "object_name": extra["name"],
                "perms": index_link_perms(request.user, can_view=can_view),
                "admin_url": reverse(extra["admin_url"]),
                "view_only": False,
            },
        )
    return visible


def _apply_fittings_app_list(app_list: list[dict], request) -> list[dict]:
    for app in app_list:
        if app["app_label"] == "fittings":
            app["models"] = _build_fittings_index_models(
                app["models"], request
            )
    return app_list


def _get_custom_fittings_admin_urls():
    return [
        path(
            "fittings/manage/fittings/",
            admin.site.admin_view(fittings_manage_view),
            name="fittings_manage_fittings",
        ),
        path(
            "fittings/manage/doctrines/",
            admin.site.admin_view(doctrines_manage_view),
            name="fittings_manage_doctrines",
        ),
    ]


def apply_fittings_admin_customizations():
    """Chain fittings admin URLs and sidebar after other app patches."""
    if getattr(admin.site, _FITTINGS_ADMIN_PATCHED_ATTR, False):
        return

    fittings_previous_get_app_list = admin.site.get_app_list

    def _fittings_get_app_list(request, app_label=None):
        app_list = fittings_previous_get_app_list(request, app_label)
        return _apply_fittings_app_list(app_list, request)

    admin.site.get_app_list = _fittings_get_app_list

    fittings_previous_get_urls = admin.site.get_urls

    def _fittings_get_urls():
        return _get_custom_fittings_admin_urls() + fittings_previous_get_urls()

    admin.site.get_urls = _fittings_get_urls

    # Scope module-substitution FK autocomplete without replacing the widget.
    # pylint: disable-next=import-outside-toplevel
    from fittings.admin_autocomplete import (
        ModuleSubstitutionAutocompleteJsonView,
    )

    def _module_sub_autocomplete_view(request):
        return ModuleSubstitutionAutocompleteJsonView.as_view(
            admin_site=admin.site
        )(request)

    admin.site.autocomplete_view = _module_sub_autocomplete_view
    setattr(admin.site, _FITTINGS_ADMIN_PATCHED_ATTR, True)
