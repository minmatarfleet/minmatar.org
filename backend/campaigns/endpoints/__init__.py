"""Compose the campaigns HTTP API.

Import order is route order: ``/readiness`` has to be registered before
``/{slug}`` or the slug pattern swallows it. The choices and payout-code
routes go first for the same reason.
"""

# pylint: disable=unused-import
from campaigns.endpoints.base import router
from campaigns.endpoints import get_choices  # noqa: F401
from campaigns.endpoints import get_payout_codes  # noqa: F401
from campaigns.endpoints import put_payout_code  # noqa: F401
from campaigns.endpoints import member  # noqa: F401
from campaigns.endpoints import manage  # noqa: F401

# Before delete_structure: its /structures/{structure_id} would take the path.
from campaigns.endpoints import post_structure_owner_check  # noqa: F401
from campaigns.endpoints import delete_fitting  # noqa: F401
from campaigns.endpoints import delete_party  # noqa: F401
from campaigns.endpoints import delete_structure  # noqa: F401
from campaigns.endpoints import delete_system  # noqa: F401
from campaigns.endpoints import get_settings  # noqa: F401
from campaigns.endpoints import patch_settings  # noqa: F401
from campaigns.endpoints import post_fitting  # noqa: F401
from campaigns.endpoints import post_order_draft  # noqa: F401
from campaigns.endpoints import post_order_publish  # noqa: F401
from campaigns.endpoints import post_system  # noqa: F401
from campaigns.endpoints import public  # noqa: F401
from campaigns.endpoints import get_timers  # noqa: F401
from campaigns.endpoints import post_timer  # noqa: F401
from campaigns.endpoints import get_timer_tokens  # noqa: F401
from campaigns.endpoints import post_timer_token  # noqa: F401
from campaigns.endpoints import delete_timer_token  # noqa: F401
from campaigns.endpoints import get_destruction  # noqa: F401
from campaigns.endpoints import get_war  # noqa: F401
from campaigns.endpoints import get_battles  # noqa: F401
from campaigns.endpoints import get_battle_stats  # noqa: F401
from campaigns.endpoints import get_structure_losses  # noqa: F401
from campaigns.endpoints import get_active_pilots  # noqa: F401
from campaigns.endpoints import post_battle_report  # noqa: F401
from campaigns.endpoints import delete_battle_report  # noqa: F401
from campaigns.endpoints import post_battle_open_report  # noqa: F401
from campaigns.endpoints import get_coordination  # noqa: F401
from campaigns.endpoints import put_coordination  # noqa: F401
from campaigns.endpoints import post_coordinator  # noqa: F401
from campaigns.endpoints import delete_coordinator  # noqa: F401
from campaigns.endpoints import post_coordinator_invite  # noqa: F401
from campaigns.endpoints import post_doctrine  # noqa: F401
from campaigns.endpoints import delete_doctrine  # noqa: F401
from campaigns.endpoints import patch_fitting  # noqa: F401
from campaigns.endpoints import get_discord_bot_connect  # noqa: F401
from campaigns.endpoints import get_discord_bot_callback  # noqa: F401
from campaigns.endpoints import get_discord_report_campaigns  # noqa: F401
from campaigns.endpoints import post_discord_report  # noqa: F401
from campaigns.endpoints import get_discord_bot_access  # noqa: F401
from campaigns.endpoints import get_discord_links  # noqa: F401
from campaigns.endpoints import patch_discord_link  # noqa: F401
from campaigns.endpoints import delete_discord_link  # noqa: F401
from campaigns.endpoints import get_role_suggestions  # noqa: F401
from campaigns.endpoints import get_roles  # noqa: F401
from campaigns.endpoints import post_roles_sync  # noqa: F401
from campaigns.endpoints import post_role_member  # noqa: F401
from campaigns.endpoints import delete_role_member  # noqa: F401
from campaigns.endpoints import post_role_member_invite  # noqa: F401
from campaigns.endpoints import patch_role  # noqa: F401
from campaigns.endpoints import get_content  # noqa: F401
from campaigns.endpoints import post_content  # noqa: F401

# Before delete_content: its "/{slug}/content/{post_id}" would swallow "pin".
from campaigns.endpoints import put_content_pin  # noqa: F401
from campaigns.endpoints import delete_content  # noqa: F401
from campaigns.endpoints import get_people  # noqa: F401

__all__ = ["router"]
