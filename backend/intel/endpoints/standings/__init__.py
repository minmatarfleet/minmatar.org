"""Where we stand with other groups: /api/intel/standings."""

from intel.endpoints.affiliations import build_router
from intel.endpoints.standings import (
    delete_coalition,
    delete_recommendation,
    delete_record,
    delete_standing,
    get_agreements,
    get_coalition_options,
    get_group,
    get_search,
    get_standings,
    patch_coalition,
    patch_record,
    post_campaign,
    post_coalition,
    post_coalition_leave,
    post_end,
    post_read,
    post_recommendation,
    post_record,
    put_standing,
)

# The fixed paths before /{kind}/{eve_id}, so they aren't read as a kind.
standings_router = build_router(
    get_standings,
    get_search,
    get_agreements,
    get_coalition_options,
    post_coalition,
    patch_coalition,
    delete_coalition,
    post_coalition_leave,
    post_campaign,
    patch_record,
    delete_record,
    post_end,
    delete_recommendation,
    get_group,
    put_standing,
    delete_standing,
    post_read,
    post_record,
    post_recommendation,
)

__all__ = ["standings_router"]
