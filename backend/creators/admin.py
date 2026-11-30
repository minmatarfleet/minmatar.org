from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import path, reverse
from django.views.decorators.http import require_POST

from creators.models import CreatorAccount, CreatorItem, CreatorProvider
from creators.oauth import OAuthError
from creators.official import (
    OFFICIAL_REDDIT_USERNAME,
    OFFICIAL_USERNAME,
    link_official_reddit,
    official_accounts,
    official_user,
)
from creators.router import begin_oauth

OFFICIAL_OAUTH_PROVIDERS = (CreatorProvider.YOUTUBE, CreatorProvider.TWITCH)


@admin.register(CreatorAccount)
class CreatorAccountAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "official",
        "provider",
        "platform_username",
        "platform_user_id",
        "is_live",
        "token_invalid",
        "import_start_at",
        "discord_channel_id",
        "last_synced_at",
        "updated_at",
    )
    list_filter = ("provider", "is_live", "token_invalid")
    search_fields = (
        "platform_username",
        "platform_user_id",
        "user__username",
    )
    readonly_fields = (
        "created_at",
        "updated_at",
        "access_token_preview",
        "refresh_token_preview",
    )
    exclude = ("access_token", "refresh_token")
    change_list_template = "admin/creators/creatoraccount/change_list.html"

    @admin.display(boolean=True, description="Minmatar Fleet")
    def official(self, obj: CreatorAccount) -> bool:
        return obj.user.username == OFFICIAL_USERNAME

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path(
                "official/<str:provider>/link/",
                view(require_POST(self.link_official_view)),
                name="creators_creatoraccount_link_official",
            ),
            path(
                "official/linked/",
                view(self.official_linked_view),
                name="creators_creatoraccount_official_linked",
            ),
        ] + super().get_urls()

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        if request.user.is_superuser:
            linked = {a.provider: a for a in official_accounts()}
            extra_context["official_rows"] = [
                {
                    "provider": value,
                    "label": label,
                    "account": linked.get(value),
                    "oauth": value in OFFICIAL_OAUTH_PROVIDERS,
                }
                for value, label in CreatorProvider.choices
            ]
            extra_context["official_reddit_username"] = (
                OFFICIAL_REDDIT_USERNAME
            )
        return super().changelist_view(request, extra_context=extra_context)

    def link_official_view(self, request, provider: str):
        """Superusers link the alliance's own accounts to the service user."""
        if not request.user.is_superuser:
            raise PermissionDenied
        changelist = reverse("admin:creators_creatoraccount_changelist")
        if provider == CreatorProvider.REDDIT:
            username = request.POST.get("username") or OFFICIAL_REDDIT_USERNAME
            try:
                account = link_official_reddit(username)
            except ValueError:
                self.message_user(
                    request, "Enter a Reddit username.", messages.ERROR
                )
                return redirect(changelist)
            self.message_user(
                request,
                f"Linked u/{account.platform_username} as Minmatar Fleet.",
            )
            return redirect(changelist)
        if provider not in OFFICIAL_OAUTH_PROVIDERS:
            raise PermissionDenied
        try:
            url = begin_oauth(
                request,
                provider,
                official_user(),
                reverse("admin:creators_creatoraccount_official_linked"),
            )
        except OAuthError as exc:
            self.message_user(
                request, f"Can't start the connect: {exc.code}", messages.ERROR
            )
            return redirect(changelist)
        return redirect(url)

    def official_linked_view(self, request):
        """Where the OAuth callback lands. The changelist would read its
        query string as filters, so report it here and move on."""
        if not request.user.is_superuser:
            raise PermissionDenied
        connected = request.GET.get("connected")
        if connected:
            self.message_user(
                request, f"Linked the Minmatar Fleet {connected} account."
            )
        else:
            error = request.GET.get("error", "unknown")
            self.message_user(
                request,
                f"The connect didn't finish ({error}).",
                messages.ERROR,
            )
        return redirect("admin:creators_creatoraccount_changelist")

    @admin.display(description="Access token")
    def access_token_preview(self, obj: CreatorAccount) -> str:
        return _truncate_token(obj.access_token)

    @admin.display(description="Refresh token")
    def refresh_token_preview(self, obj: CreatorAccount) -> str:
        return _truncate_token(obj.refresh_token)


@admin.register(CreatorItem)
class CreatorItemAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "provider",
        "kind",
        "title",
        "account",
        "published_at",
        "announced_at",
        "external_id",
    )
    list_filter = ("provider", "kind")
    search_fields = ("title", "external_id", "url")
    raw_id_fields = ("account",)


def _truncate_token(value: str | None) -> str:
    if not value:
        return ""
    if len(value) <= 12:
        return "***"
    return f"{value[:4]}…{value[-4:]}"
