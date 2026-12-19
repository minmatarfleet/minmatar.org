"""Tribes API router — composed from per-resource sub-routers."""

from ninja import Router

from tribes.endpoints.chief_assign import router as chief_assign_router
from tribes.endpoints.configuration import router as configuration_router
from tribes.endpoints.chief_volunteers import router as chief_volunteers_router
from tribes.endpoints.events import router as events_router
from tribes.endpoints.external_guild import router as external_guild_router
from tribes.endpoints.group_external_guild import (
    router as group_external_guild_router,
)
from tribes.endpoints.groups import router as groups_router
from tribes.endpoints.invitations import router as invitations_router
from tribes.endpoints.memberships import router as memberships_router
from tribes.endpoints.publishing import router as publishing_router
from tribes.endpoints.ranks import router as ranks_router
from tribes.endpoints.requirements import router as requirements_router
from tribes.endpoints.tribe_discord import router as tribe_discord_router
from tribes.endpoints.tribes import router as tribes_router

router = Router(tags=["Tribes"])
# External-guild paths first so "/external-guild/..." is not captured as tribe_id.
router.add_router("", external_guild_router)
# Fixed-prefix publishing paths ("/groups/...", "/publishable-groups").
router.add_router("", publishing_router)
# "/groups/{group_id}/external-guild" (#3001), fixed prefix like publishing.
router.add_router("", group_external_guild_router)
# "/groups/{group_id}/ranks" (#3001), fixed prefix like publishing.
router.add_router("", ranks_router)
# "/groups/{group_id}/requirements" (#3001), fixed prefix like publishing.
router.add_router("", requirements_router)
# Superuser configuration and chief tools: fixed "/groups/..." and
# "/config-log" paths, and "/{tribe_id}/settings" and ".../step-down".
router.add_router("", configuration_router)
router.add_router("", events_router)
# "/invitations/..." before "/{tribe_id}/..." routes.
router.add_router("", invitations_router)
router.add_router("", chief_volunteers_router)
router.add_router("", chief_assign_router)
# "/discord/bot/callback" before "/{tribe_id}".
router.add_router("", tribe_discord_router)
router.add_router("", tribes_router)
router.add_router("", groups_router)
router.add_router("", memberships_router)

__all__ = ["router"]
