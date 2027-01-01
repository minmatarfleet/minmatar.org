"""
URL configuration for app project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic.base import RedirectView
from ninja import NinjaAPI

from authentication import UnauthorizedError
from tech.testdata import setup_test_data
from tech.router import router as tech_router

from agent_access import oauth_views
from agent_access.endpoints import router as assistants_router
from agent_access.views import (
    esi_mcp_endpoint,
    mcp_endpoint,
    media_mcp_endpoint,
    pilot_mcp_endpoint,
    reddit_mcp_endpoint,
)

from alliance.router import router as alliance_router
from applications.router import router as applications_router
from combatlog.router import router as combatlog_router
from discord.router import router as discord_router
from discord.views import discord_login
from eveonline.routers import router
from fittings.router import (
    change_requests_router,
    doctrines_router,
    fittings_router,
)
from fleets.router import router as fleets_router
from freight.router import router as freight_router
from buyback.router import router as buyback_router
from tribes.router import router as tribes_router
from industry.router import router as industry_router
from market.router import router as market_router
from moons.router import moons_paste_router, moons_router
from onboarding.router import router as onboarding_router
from page_progress.router import router as page_progress_router
from learning.router import router as learning_router
from posts.router import router as posts_router
from achievements.endpoints import router as achievements_router
from idle_assets.endpoints import router as idle_assets_router
from referrals.router import router as referrals_router
from reminders.router import router as reminders_router
from srp.router import router as srp_router
from structures.router import router as structures_router
from universe.endpoints import router as universe_structures_router
from universe.endpoints.jump_planner import router as jump_planner_router
from universe.router import router as universe_router
from users.router import router as users_router
from users.eve_views import eve_mobile_sso_complete
from voice.endpoints import router as voice_router
from voice.views import voice_sso_complete
from subscriptions.router import router as subscription_router
from notifications.router import router as notifications_router
from feed.router import router as feed_router
from help_tickets.router import router as help_tickets_router
from creators.router import router as creators_router
from reddit.router import router as reddit_router
from recruitment.router import router as recruitment_router
from surveys.router import router as surveys_router
from campaigns.router import router as campaigns_router
from battlereports.router import router as battlereports_router
from capabilities.endpoints import router as training_router
from intel.router import router as intel_router
from groups.endpoints import router as features_router
from manage_hub.router import router as manage_router
from taskboard.router import router as tasks_router
from dual_citizens.router import router as dual_citizens_router
from exits.router import router as exits_router
from publishing.endpoints import router as publishing_router
from esi_health.router import router as esi_health_router

api = NinjaAPI(title="Minmatar Fleet API", version="1.0.0")
api.add_router("users/", users_router)
api.add_router("alliance/", alliance_router)
api.add_router("eveonline/", router)
api.add_router("tribes/", tribes_router)
api.add_router("applications/", applications_router)
api.add_router("fittings/", fittings_router)
api.add_router("doctrines/", doctrines_router)
api.add_router("change-requests/", change_requests_router)
api.add_router("structures/", structures_router)
api.add_router("fleets", fleets_router)
api.add_router("features", features_router)
api.add_router("freight", freight_router)
api.add_router("buyback", buyback_router)
api.add_router("blog", posts_router)
api.add_router("combatlog", combatlog_router)
api.add_router("moons", moons_router)
api.add_router("universe/", universe_router)
api.add_router("universe/structures", universe_structures_router)
api.add_router("universe/jump-planner", jump_planner_router)
api.add_router("moon_paste", moons_paste_router)
api.add_router("market", market_router)
api.add_router("industry", industry_router)
api.add_router("referrals", referrals_router)
api.add_router("achievements", achievements_router)
api.add_router("idle-assets", idle_assets_router)
api.add_router("reminders", reminders_router)
api.add_router("srp", srp_router)
api.add_router("onboarding", onboarding_router)
api.add_router("page-progress", page_progress_router)
api.add_router("learning", learning_router)
api.add_router("tech", tech_router)
api.add_router("feed", feed_router)
api.add_router("subscriptions", subscription_router)
api.add_router("notifications", notifications_router)
api.add_router("discord", discord_router)
api.add_router("help-tickets", help_tickets_router)
api.add_router("creators", creators_router)
api.add_router("reddit", reddit_router)
api.add_router("recruitment", recruitment_router)
api.add_router("surveys", surveys_router)
api.add_router("campaigns", campaigns_router)
api.add_router("brs", battlereports_router)
api.add_router("training", training_router)
api.add_router("intel", intel_router)
api.add_router("manage", manage_router)
api.add_router("tasks", tasks_router)
api.add_router("exits", exits_router)
api.add_router("dual-citizens", dual_citizens_router)
api.add_router("publishing", publishing_router)
api.add_router("voice", voice_router)
api.add_router("esi-health", esi_health_router)
api.add_router("assistants", assistants_router)


@api.exception_handler(UnauthorizedError)
def unauthorized(request, exc):
    return api.create_response(request, {"detail": str(exc)}, status=401)


urlpatterns = [
    path("", RedirectView.as_view(url="api/docs")),
    path(
        "api/users/eve/complete/",
        eve_mobile_sso_complete,
        name="eve_mobile_sso_complete",
    ),
    path(
        "api/voice/complete/",
        voice_sso_complete,
        name="voice_sso_complete",
    ),
    path(
        "api/agent/discord/mcp",
        mcp_endpoint,
        name="agent_discord_mcp",
    ),
    path(
        "api/agent/esi/mcp",
        esi_mcp_endpoint,
        name="agent_esi_mcp",
    ),
    path(
        "api/agent/reddit/mcp",
        reddit_mcp_endpoint,
        name="agent_reddit_mcp",
    ),
    path(
        "api/agent/media/mcp",
        media_mcp_endpoint,
        name="agent_media_mcp",
    ),
    path("api/agent/mcp", pilot_mcp_endpoint, name="agent_pilot_mcp"),
    path(
        ".well-known/oauth-protected-resource/api/agent/mcp",
        oauth_views.protected_resource_metadata,
        name="agent_oauth_resource_metadata",
    ),
    path(
        ".well-known/oauth-protected-resource",
        oauth_views.protected_resource_metadata,
    ),
    path(
        ".well-known/oauth-authorization-server",
        oauth_views.authorization_server_metadata,
        name="agent_oauth_metadata",
    ),
    path(
        "api/agent/oauth/register",
        oauth_views.register,
        name="agent_oauth_register",
    ),
    path(
        "api/agent/oauth/authorize",
        oauth_views.authorize,
        name="agent_oauth_authorize",
    ),
    path("api/agent/oauth/token", oauth_views.token, name="agent_oauth_token"),
    path(
        "api/agent/oauth/revoke", oauth_views.revoke, name="agent_oauth_revoke"
    ),
    path("api/", api.urls),
    path("admin/login/", discord_login, name="discord_login_override"),
    path(
        "admin/login/?next=/admin/",
        discord_login,
        name="discord_login_override_2",
    ),
    path("admin/", admin.site.urls),
    path("sso/", include("esi.urls")),
    path("oauth2/", include("discord.urls")),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

if settings.SETUP_TEST_DATA:
    # Initialise data when running with an local development database.
    # This is done in urls.py because we know it is only called once.
    print("Starting in local development mode")
    setup_test_data()
