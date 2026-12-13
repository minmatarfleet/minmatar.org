from django.contrib import admin

from voice.models import (
    VoiceAuditEvent,
    VoiceBan,
    VoiceCertificate,
    VoiceChannelLease,
    VoiceExemption,
    VoiceGrant,
    VoiceIdentity,
)


class VoiceCertificateInline(admin.TabularInline):
    model = VoiceCertificate
    extra = 0
    readonly_fields = ("cert_hash", "created_at", "last_used_at")


@admin.register(VoiceIdentity)
class VoiceIdentityAdmin(admin.ModelAdmin):
    list_display = ("character_name", "character_id", "id", "created_at")
    search_fields = ("character_name", "character_id")
    readonly_fields = ("owner_hash",)
    inlines = [VoiceCertificateInline]


@admin.register(VoiceBan)
class VoiceBanAdmin(admin.ModelAdmin):
    list_display = (
        "character_name",
        "character_id",
        "reason",
        "created_at",
        "expires_at",
        "lifted_at",
    )
    search_fields = ("character_name", "character_id")


@admin.register(VoiceExemption)
class VoiceExemptionAdmin(admin.ModelAdmin):
    """Community voice for one pilot without standing access. A ban still
    wins, and only an account's main can use it."""

    list_display = (
        "character_name",
        "character_id",
        "reason",
        "created_by",
        "created_at",
        "expires_at",
        "lifted_at",
    )
    search_fields = ("character_name", "character_id")
    readonly_fields = ("created_by", "created_at")

    def get_readonly_fields(self, request, obj=None):
        # Moving an exemption to another pilot would leave the first one
        # with voice until the hourly rebuild: lift it and add a new one.
        if obj is not None:
            return (*self.readonly_fields, "character_id")
        return self.readonly_fields

    def save_model(self, request, obj, form, change):
        if not change and obj.created_by_id is None:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        VoiceAuditEvent.record(
            VoiceAuditEvent.KIND_EXEMPTION,
            character_id=obj.character_id,
            actor=request.user,
            action="changed" if change else "added",
            expires_at=obj.expires_at.isoformat() if obj.expires_at else None,
            lifted=obj.lifted_at is not None,
        )

    def delete_model(self, request, obj):
        VoiceAuditEvent.record(
            VoiceAuditEvent.KIND_EXEMPTION,
            character_id=obj.character_id,
            actor=request.user,
            action="deleted",
        )
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for obj in queryset:
            self.delete_model(request, obj)


@admin.register(VoiceGrant)
class VoiceGrantAdmin(admin.ModelAdmin):
    list_display = ("character_id", "fleet", "source", "role", "expires_at")
    list_filter = ("source", "role")
    search_fields = ("character_id",)
    raw_id_fields = ("fleet",)


@admin.register(VoiceChannelLease)
class VoiceChannelLeaseAdmin(admin.ModelAdmin):
    list_display = (
        "branch",
        "fleet",
        "started_at",
        "release_after",
        "released_at",
    )
    raw_id_fields = ("fleet",)


@admin.register(VoiceAuditEvent)
class VoiceAuditEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "character_id", "fleet_id", "actor")
    list_filter = ("kind",)
    search_fields = ("character_id",)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
