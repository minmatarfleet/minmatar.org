from ninja import Router

from eveonline.endpoints.corporations import (
    get_corporation_refresh,
    delete_corporation_affiliation,
    get_affiliation_type,
    get_affiliation_type_corporation_search,
    get_affiliation_type_impact,
    get_affiliation_types,
    get_corporation_affiliations,
    put_corporation_affiliation,
    delete_corporation_discord,
    delete_corporation_discord_bot,
    delete_corporation_forwarding_rule,
    delete_corporation_fleet_follow,
    get_corporation_discord,
    get_corporation_discord_corporations,
    get_corporation_discord_invites,
    get_corporation_forwarding_rules,
    get_corporation_fleet_follows,
    get_corporation_page_text,
    get_corporation_discord_bot_callback,
    get_corporation_discord_bot_connect,
    post_corporation_discord_bot_refresh,
    post_corporation_discord_check,
    post_corporation_discord_corporations,
    post_corporation_discord_invites,
    post_corporation_discord_invites_refresh,
    post_corporation_discord_members_approve,
    post_corporation_discord_members_exempt,
    post_corporation_discord_offer,
    post_corporation_discord_roles_refresh,
    post_corporation_discord_roles_strip_approve,
    post_corporation_refresh,
    put_corporation_discord,
    put_corporation_discord_members,
    put_corporation_discord_roles,
    put_corporation_activity_focus,
    put_corporation_channel_pause,
    put_corporation_forwarding_rule,
    put_corporation_takes_applications,
    put_corporation_fleet_follow,
    put_corporation_page_text,
)
from eveonline.endpoints.corporations.get_corp_member_details import (
    router as get_corp_member_details_router,
)
from eveonline.endpoints.corporations.get_corp_member_insights import (
    router as get_corp_member_insights_router,
)
from eveonline.endpoints.corporations.post_corp_member_promote import (
    router as post_corp_member_promote_router,
)
from eveonline.endpoints.corporations.post_corp_member_status import (
    router as post_corp_member_status_router,
)
from eveonline.endpoints.corporations.post_corp_member_status_bulk import (
    router as post_corp_member_status_bulk_router,
)
from eveonline.endpoints.corporations.get_corp_member_top import (
    router as get_corp_member_top_router,
)
from eveonline.endpoints.corporations.get_corporation_admin import (
    router as get_corporation_admin_router,
)
from eveonline.endpoints.corporations.get_corporation_applications_open import (
    router as get_corporation_applications_open_router,
)
from eveonline.endpoints.corporations.get_corporation_by_id import (
    router as get_corporation_by_id_router,
)
from eveonline.endpoints.corporations.get_corporation_by_slug import (
    router as get_corporation_by_slug_router,
)
from eveonline.endpoints.corporations.get_corporation_graduation import (
    router as get_corporation_graduation_router,
)
from eveonline.endpoints.corporations.post_corporation_graduation_review import (
    router as post_corporation_graduation_review_router,
)
from eveonline.endpoints.corporations.get_corporation_info import (
    router as get_corporation_info_router,
)
from eveonline.endpoints.corporations.get_corporations import (
    router as get_corporations_router,
)
from eveonline.endpoints.corporations.get_managed_corp_ids import (
    router as get_managed_corp_ids_router,
)

router = Router(tags=["Corporations"])
router.add_router("", get_corporations_router)
router.add_router("", get_corporation_by_slug_router)
router.add_router("", get_corporation_by_id_router)
router.add_router("", get_corporation_info_router)
router.add_router("", get_corp_member_details_router)
router.add_router("", get_corp_member_insights_router)
router.add_router("", post_corp_member_promote_router)
router.add_router("", post_corp_member_status_router)
router.add_router("", post_corp_member_status_bulk_router)
router.add_router("", get_corp_member_top_router)
router.add_router("", get_corporation_admin_router)
router.add_router("", get_corporation_applications_open_router)
router.add_router("", get_managed_corp_ids_router)
router.add_router("", get_corporation_graduation_router)
router.add_router("", post_corporation_graduation_review_router)

# The Discord endpoints share a path, so they go on one router: ninja answers
# 405 when a second router repeats a path with another method.
discord_router = Router(tags=["Corporations"])
for endpoint in (
    get_corporation_discord,
    put_corporation_discord,
    put_corporation_discord_roles,
    delete_corporation_discord,
    post_corporation_discord_check,
    get_corporation_discord_bot_connect,
    get_corporation_discord_bot_callback,
    delete_corporation_discord_bot,
    post_corporation_discord_bot_refresh,
    post_corporation_discord_roles_refresh,
    put_corporation_discord_members,
    post_corporation_discord_members_exempt,
    post_corporation_discord_members_approve,
    post_corporation_discord_roles_strip_approve,
    get_corporation_discord_invites,
    post_corporation_discord_invites,
    post_corporation_discord_invites_refresh,
    get_corporation_discord_corporations,
    post_corporation_discord_corporations,
    post_corporation_discord_offer,
    get_corporation_fleet_follows,
    put_corporation_fleet_follow,
    delete_corporation_fleet_follow,
    get_corporation_forwarding_rules,
    put_corporation_forwarding_rule,
    delete_corporation_forwarding_rule,
    put_corporation_channel_pause,
):
    view = getattr(endpoint, endpoint.__name__.rsplit(".", 1)[-1])
    getattr(discord_router, endpoint.METHOD)(
        endpoint.PATH, **endpoint.ROUTE_SPEC
    )(view)
router.add_router("", discord_router)

# The page text endpoints share a path too.
page_text_router = Router(tags=["Corporations"])
for endpoint in (
    get_corporation_page_text,
    put_corporation_page_text,
    put_corporation_activity_focus,
    put_corporation_takes_applications,
):
    view = getattr(endpoint, endpoint.__name__.rsplit(".", 1)[-1])
    getattr(page_text_router, endpoint.METHOD)(
        endpoint.PATH, **endpoint.ROUTE_SPEC
    )(view)
router.add_router("", page_text_router)

# The affiliation endpoints share a path as well (#3004).
affiliations_router = Router(tags=["Corporations"])
for endpoint in (
    get_corporation_affiliations,
    put_corporation_affiliation,
    delete_corporation_affiliation,
    get_affiliation_types,
    get_affiliation_type,
    get_affiliation_type_corporation_search,
    get_affiliation_type_impact,
):
    view = getattr(endpoint, endpoint.__name__.rsplit(".", 1)[-1])
    getattr(affiliations_router, endpoint.METHOD)(
        endpoint.PATH, **endpoint.ROUTE_SPEC
    )(view)
router.add_router("", affiliations_router)

# GET and POST share the refresh path.
refresh_router = Router(tags=["Corporations"])
for endpoint in (get_corporation_refresh, post_corporation_refresh):
    view = getattr(endpoint, endpoint.__name__.rsplit(".", 1)[-1])
    getattr(refresh_router, endpoint.METHOD)(
        endpoint.PATH, **endpoint.ROUTE_SPEC
    )(view)
router.add_router("", refresh_router)

__all__ = ["router"]
