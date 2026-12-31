"""Per-fleet operations (detail, members, tracking, etc.)."""

from fleets.endpoints.fleet.get_fleet_scouting import (
    METHOD as get_fleet_scouting_method,
    PATH as get_fleet_scouting_path,
    ROUTE_SPEC as get_fleet_scouting_spec,
    get_fleet_scouting,
)
from fleets.endpoints.fleet.get_fleet_scouting_pilots import (
    METHOD as get_fleet_scouting_pilots_method,
    PATH as get_fleet_scouting_pilots_path,
    ROUTE_SPEC as get_fleet_scouting_pilots_spec,
    get_fleet_scouting_pilots,
)
from fleets.endpoints.fleet.post_fleet_scouting import (
    METHOD as post_fleet_scouting_method,
    PATH as post_fleet_scouting_path,
    ROUTE_SPEC as post_fleet_scouting_spec,
    post_fleet_scouting,
)
from fleets.endpoints.fleet.post_fleet_scouting_claim import (
    METHOD as post_fleet_scouting_claim_method,
    PATH as post_fleet_scouting_claim_path,
    ROUTE_SPEC as post_fleet_scouting_claim_spec,
    post_fleet_scouting_claim,
)
from fleets.endpoints.fleet.post_scouting_discord_claim import (
    METHOD as post_scouting_discord_claim_method,
    PATH as post_scouting_discord_claim_path,
    ROUTE_SPEC as post_scouting_discord_claim_spec,
    post_scouting_discord_claim,
)
from fleets.endpoints.fleet.post_fleet_scouting_report import (
    METHOD as post_fleet_scouting_report_method,
    PATH as post_fleet_scouting_report_path,
    ROUTE_SPEC as post_fleet_scouting_report_spec,
    post_fleet_scouting_report,
)
from fleets.endpoints.fleet.delete_fleet_scouting import (
    METHOD as delete_fleet_scouting_method,
    PATH as delete_fleet_scouting_path,
    ROUTE_SPEC as delete_fleet_scouting_spec,
    delete_fleet_scouting,
)
from fleets.endpoints.fleet.delete_fleet_scouting_claim import (
    METHOD as delete_fleet_scouting_claim_method,
    PATH as delete_fleet_scouting_claim_path,
    ROUTE_SPEC as delete_fleet_scouting_claim_spec,
    delete_fleet_scouting_claim,
)
from fleets.endpoints.fleet.delete_fleet_media import (
    METHOD as delete_fleet_media_method,
    PATH as delete_fleet_media_path,
    ROUTE_SPEC as delete_fleet_media_spec,
    delete_fleet_media,
)
from fleets.endpoints.fleet.get_fleet_media import (
    METHOD as get_fleet_media_method,
    PATH as get_fleet_media_path,
    ROUTE_SPEC as get_fleet_media_spec,
    get_fleet_media,
)
from fleets.endpoints.fleet.post_fleet_log_link import (
    METHOD as post_fleet_log_link_method,
    PATH as post_fleet_log_link_path,
    ROUTE_SPEC as post_fleet_log_link_spec,
    post_fleet_log_link,
)
from fleets.endpoints.fleet.post_fleet_media_request import (
    METHOD as post_fleet_media_request_method,
    PATH as post_fleet_media_request_path,
    ROUTE_SPEC as post_fleet_media_request_spec,
    post_fleet_media_request,
)
from fleets.endpoints.fleet.post_fleet_screenshot_upload import (
    METHOD as post_fleet_screenshot_upload_method,
    PATH as post_fleet_screenshot_upload_path,
    ROUTE_SPEC as post_fleet_screenshot_upload_spec,
    post_fleet_screenshot_upload,
)
from fleets.endpoints.fleet.post_fleet_screenshots import (
    METHOD as post_fleet_screenshots_method,
    PATH as post_fleet_screenshots_path,
    ROUTE_SPEC as post_fleet_screenshots_spec,
    post_fleet_screenshots,
)
from fleets.endpoints.fleet.post_fleet_video import (
    METHOD as post_fleet_video_method,
    PATH as post_fleet_video_path,
    ROUTE_SPEC as post_fleet_video_spec,
    post_fleet_video,
)
from fleets.endpoints.fleet.get_fleet_aar import (
    METHOD as get_fleet_aar_method,
    PATH as get_fleet_aar_path,
    ROUTE_SPEC as get_fleet_aar_spec,
    get_fleet_aar,
)
from fleets.endpoints.fleet.get_fleet_aar_draft import (
    METHOD as get_fleet_aar_draft_method,
    PATH as get_fleet_aar_draft_path,
    ROUTE_SPEC as get_fleet_aar_draft_spec,
    get_fleet_aar_draft,
)
from fleets.endpoints.fleet.post_fleet_aar_battle_report import (
    METHOD as post_fleet_aar_battle_report_method,
    PATH as post_fleet_aar_battle_report_path,
    ROUTE_SPEC as post_fleet_aar_battle_report_spec,
    post_fleet_aar_battle_report,
)
from fleets.endpoints.fleet.post_fleet_aar_image import (
    METHOD as post_fleet_aar_image_method,
    PATH as post_fleet_aar_image_path,
    ROUTE_SPEC as post_fleet_aar_image_spec,
    post_fleet_aar_image,
)
from fleets.endpoints.fleet.put_fleet_aar import (
    METHOD as put_fleet_aar_method,
    PATH as put_fleet_aar_path,
    ROUTE_SPEC as put_fleet_aar_spec,
    put_fleet_aar,
)
from fleets.endpoints.fleet.delete_fleet import (
    PATH as delete_fleet_path,
    ROUTE_SPEC as delete_fleet_spec,
    delete_fleet as delete_fleet_by_id,
    METHOD as delete_fleet_method,
)
from fleets.endpoints.fleet.delete_fleet_role_volunteer import (
    PATH as delete_fleet_role_volunteer_path,
    ROUTE_SPEC as delete_fleet_role_volunteer_spec,
    delete_fleet_role_volunteer,
    METHOD as delete_fleet_role_volunteer_method,
)
from fleets.endpoints.fleet.get_fleet_missing_signups import (
    PATH as get_fleet_missing_signups_path,
    ROUTE_SPEC as get_fleet_missing_signups_spec,
    get_fleet_missing_signups,
    METHOD as get_fleet_missing_signups_method,
)
from fleets.endpoints.fleet.post_fleet_missing_signups_nudge import (
    PATH as post_fleet_missing_signups_nudge_path,
    ROUTE_SPEC as post_fleet_missing_signups_nudge_spec,
    nudge_fleet_missing_signups,
    METHOD as post_fleet_missing_signups_nudge_method,
)
from fleets.endpoints.fleet.get_fleet_my_srp import (
    PATH as get_fleet_my_srp_path,
    ROUTE_SPEC as get_fleet_my_srp_spec,
    get_fleet_my_srp,
    METHOD as get_fleet_my_srp_method,
)
from fleets.endpoints.fleet.get_fleet_mining import (
    PATH as get_fleet_mining_path,
    ROUTE_SPEC as get_fleet_mining_spec,
    get_fleet_mining,
    METHOD as get_fleet_mining_method,
)
from fleets.endpoints.fleet.get_fleet_participants import (
    PATH as get_fleet_participants_path,
    ROUTE_SPEC as get_fleet_participants_spec,
    get_fleet_participants,
    METHOD as get_fleet_participants_method,
)
from fleets.endpoints.fleet.get_fleet_public_kills import (
    PATH as get_fleet_public_kills_path,
    ROUTE_SPEC as get_fleet_public_kills_spec,
    get_fleet_public_kills,
    METHOD as get_fleet_public_kills_method,
)
from fleets.endpoints.fleet.get_fleet_my_pilot_locations import (
    PATH as get_fleet_my_pilot_locations_path,
    ROUTE_SPEC as get_fleet_my_pilot_locations_spec,
    get_fleet_my_pilot_locations,
    METHOD as get_fleet_my_pilot_locations_method,
)
from fleets.endpoints.fleet.get_fleet import (
    PATH as get_fleet_path,
    ROUTE_SPEC as get_fleet_spec,
    get_fleet,
    METHOD as get_fleet_method,
)
from fleets.endpoints.fleet.get_fleet_members import (
    PATH as get_fleet_members_path,
    ROUTE_SPEC as get_fleet_members_spec,
    get_fleet_members,
    METHOD as get_fleet_members_method,
)
from fleets.endpoints.fleet.get_fleet_window import (
    PATH as get_fleet_window_path,
    ROUTE_SPEC as get_fleet_window_spec,
    get_fleet_window,
    METHOD as get_fleet_window_method,
)
from fleets.endpoints.fleet.get_fleet_window_weapons import (
    PATH as get_fleet_window_weapons_path,
    ROUTE_SPEC as get_fleet_window_weapons_spec,
    get_fleet_window_weapons,
    METHOD as get_fleet_window_weapons_method,
)
from fleets.endpoints.fleet.get_fleet_roles import (
    PATH as get_fleet_roles_path,
    ROUTE_SPEC as get_fleet_roles_spec,
    get_fleet_roles,
    METHOD as get_fleet_roles_method,
)
from fleets.endpoints.fleet.get_fleet_role_volunteers import (
    PATH as get_fleet_role_volunteers_path,
    ROUTE_SPEC as get_fleet_role_volunteers_spec,
    get_fleet_role_volunteers,
    METHOD as get_fleet_role_volunteers_method,
)
from fleets.endpoints.fleet.get_fleet_users import (
    PATH as get_fleet_users_path,
    ROUTE_SPEC as get_fleet_users_spec,
    get_fleet_users,
    METHOD as get_fleet_users_method,
)
from fleets.endpoints.fleet.patch_fleet import (
    PATH as patch_fleet_path,
    ROUTE_SPEC as patch_fleet_spec,
    update_fleet,
    METHOD as patch_fleet_method,
)
from fleets.endpoints.fleet.post_fleet_pre_ping import (
    PATH as post_fleet_pre_ping_path,
    ROUTE_SPEC as post_fleet_pre_ping_spec,
    send_pre_ping,
    METHOD as post_fleet_pre_ping_method,
)
from fleets.endpoints.fleet.post_fleet_role_volunteer import (
    PATH as post_fleet_role_volunteer_path,
    ROUTE_SPEC as post_fleet_role_volunteer_spec,
    create_fleet_role_volunteer,
    METHOD as post_fleet_role_volunteer_method,
)
from fleets.endpoints.fleet.post_fleet_tracking import (
    PATH as post_fleet_tracking_path,
    ROUTE_SPEC as post_fleet_tracking_spec,
    start_fleet,
    METHOD as post_fleet_tracking_method,
)
from fleets.endpoints.fleet.post_fleet_copy import (
    PATH as post_fleet_copy_path,
    ROUTE_SPEC as post_fleet_copy_spec,
    copy_fleet_to_date,
    METHOD as post_fleet_copy_method,
)
from fleets.endpoints.fleet.post_refresh_fleet_motd import (
    PATH as post_refresh_fleet_motd_path,
    ROUTE_SPEC as post_refresh_fleet_motd_spec,
    refresh_fleet_motd,
    METHOD as post_refresh_fleet_motd_method,
)

from fleets.endpoints.fleet.patch_fleet_ship_volunteer import (
    PATH as patch_fleet_ship_volunteer_path,
    ROUTE_SPEC as patch_fleet_ship_volunteer_spec,
    assign_fleet_ship_volunteer_system,
    METHOD as patch_fleet_ship_volunteer_method,
)
from fleets.endpoints.fleet.get_fleet_ship_volunteers import (
    PATH as get_fleet_ship_volunteers_path,
    ROUTE_SPEC as get_fleet_ship_volunteers_spec,
    get_fleet_ship_volunteers,
    METHOD as get_fleet_ship_volunteers_method,
)
from fleets.endpoints.fleet.delete_fleet_ship_volunteer import (
    PATH as delete_fleet_ship_volunteer_path,
    ROUTE_SPEC as delete_fleet_ship_volunteer_spec,
    delete_fleet_ship_volunteer,
    METHOD as delete_fleet_ship_volunteer_method,
)
from fleets.endpoints.fleet.get_fleet_refits import (
    PATH as get_fleet_refits_path,
    ROUTE_SPEC as get_fleet_refits_spec,
    get_fleet_refits,
    METHOD as get_fleet_refits_method,
)
from fleets.endpoints.fleet.post_fleet_refit import (
    PATH as post_fleet_refit_path,
    ROUTE_SPEC as post_fleet_refit_spec,
    create_fleet_refit,
    METHOD as post_fleet_refit_method,
)
from fleets.endpoints.fleet.delete_fleet_refit import (
    PATH as delete_fleet_refit_path,
    ROUTE_SPEC as delete_fleet_refit_spec,
    delete_fleet_refit,
    METHOD as delete_fleet_refit_method,
)

from fleets.endpoints.fleet.get_fleet_composition import (
    PATH as get_fleet_composition_path,
    ROUTE_SPEC as get_fleet_composition_spec,
    get_fleet_composition,
    METHOD as get_fleet_composition_method,
)
from fleets.endpoints.fleet.get_fleet_kills import (
    PATH as get_fleet_kills_path,
    ROUTE_SPEC as get_fleet_kills_spec,
    get_fleet_kills,
    METHOD as get_fleet_kills_method,
)
from fleets.endpoints.fleet.get_fleet_fights import (
    PATH as get_fleet_fights_path,
    ROUTE_SPEC as get_fleet_fights_spec,
    get_fleet_fights,
    METHOD as get_fleet_fights_method,
)
from fleets.endpoints.fleet.get_fleet_fight_report import (
    PATH as get_fleet_fight_report_path,
    ROUTE_SPEC as get_fleet_fight_report_spec,
    get_fleet_fight_report,
    METHOD as get_fleet_fight_report_method,
)
from fleets.endpoints.fleet.post_fleet_battle_segment import (
    PATH as post_fleet_battle_segment_path,
    ROUTE_SPEC as post_fleet_battle_segment_spec,
    create_fleet_battle_segment,
    METHOD as post_fleet_battle_segment_method,
)
from fleets.endpoints.fleet.delete_fleet_battle_segment import (
    PATH as delete_fleet_battle_segment_path,
    ROUTE_SPEC as delete_fleet_battle_segment_spec,
    delete_fleet_battle_segment,
    METHOD as delete_fleet_battle_segment_method,
)
from fleets.endpoints.fleet.post_fleet_fights_merge import (
    PATH as post_fleet_fights_merge_path,
    ROUTE_SPEC as post_fleet_fights_merge_spec,
    merge_fleet_fights,
    METHOD as post_fleet_fights_merge_method,
)
from fleets.endpoints.fleet.post_fleet_fights_split import (
    PATH as post_fleet_fights_split_path,
    ROUTE_SPEC as post_fleet_fights_split_spec,
    split_fleet_fights,
    METHOD as post_fleet_fights_split_method,
)
from fleets.endpoints.fleet.delete_fleet_fights_edit import (
    PATH as delete_fleet_fights_edit_path,
    ROUTE_SPEC as delete_fleet_fights_edit_spec,
    undo_fleet_fights_edit,
    METHOD as delete_fleet_fights_edit_method,
)
from fleets.endpoints.fleet.delete_fleet_fights_edits import (
    PATH as delete_fleet_fights_edits_path,
    ROUTE_SPEC as delete_fleet_fights_edits_spec,
    reset_fleet_fights,
    METHOD as delete_fleet_fights_edits_method,
)
from fleets.endpoints.fleet.get_fleet_my_pilots import (
    PATH as get_fleet_my_pilots_path,
    ROUTE_SPEC as get_fleet_my_pilots_spec,
    get_fleet_my_pilots,
    METHOD as get_fleet_my_pilots_method,
)
from fleets.endpoints.fleet.fleet_coming import ROUTES as coming_routes
from fleets.endpoints.fleet.fleet_coming_discord import (
    ROUTES as coming_discord_routes,
)
from fleets.endpoints.fleet.put_fleet_my_ship_volunteers import (
    PATH as put_fleet_my_ship_volunteers_path,
    ROUTE_SPEC as put_fleet_my_ship_volunteers_spec,
    set_my_ship_volunteers,
    METHOD as put_fleet_my_ship_volunteers_method,
)
from fleets.endpoints.fleet.get_fleet_supply import (
    PATH as get_fleet_supply_path,
    ROUTE_SPEC as get_fleet_supply_spec,
    get_fleet_supply,
    METHOD as get_fleet_supply_method,
)
from fleets.endpoints.fleet.get_fleet_fitting_access import (
    PATH as get_fleet_fitting_access_path,
    ROUTE_SPEC as get_fleet_fitting_access_spec,
    get_fleet_fitting_access,
    METHOD as get_fleet_fitting_access_method,
)
from fleets.endpoints.fleet.post_fleet_fitting import (
    PATH as post_fleet_fitting_path,
    ROUTE_SPEC as post_fleet_fitting_spec,
    create_fleet_fitting,
    METHOD as post_fleet_fitting_method,
)
from fleets.endpoints.fleet.delete_fleet_fitting import (
    PATH as delete_fleet_fitting_path,
    ROUTE_SPEC as delete_fleet_fitting_spec,
    delete_fleet_fitting,
    METHOD as delete_fleet_fitting_method,
)

from fleets.endpoints.fleet.get_fleet_mails import (
    PATH as get_fleet_mails_path,
    ROUTE_SPEC as get_fleet_mails_spec,
    get_fleet_mails,
    METHOD as get_fleet_mails_method,
)
from fleets.endpoints.fleet.post_fleet_mail import (
    PATH as post_fleet_mail_path,
    ROUTE_SPEC as post_fleet_mail_spec,
    post_fleet_mail,
    METHOD as post_fleet_mail_method,
)
from fleets.endpoints.fleet.post_fleet_mail_retry import (
    PATH as post_fleet_mail_retry_path,
    ROUTE_SPEC as post_fleet_mail_retry_spec,
    post_fleet_mail_retry,
    METHOD as post_fleet_mail_retry_method,
)

_ROUTES = (
    (
        get_fleet_users_method,
        get_fleet_users_path,
        get_fleet_users_spec,
        get_fleet_users,
    ),
    (
        get_fleet_members_method,
        get_fleet_members_path,
        get_fleet_members_spec,
        get_fleet_members,
    ),
    (
        get_fleet_window_method,
        get_fleet_window_path,
        get_fleet_window_spec,
        get_fleet_window,
    ),
    (
        get_fleet_window_weapons_method,
        get_fleet_window_weapons_path,
        get_fleet_window_weapons_spec,
        get_fleet_window_weapons,
    ),
    (
        get_fleet_roles_method,
        get_fleet_roles_path,
        get_fleet_roles_spec,
        get_fleet_roles,
    ),
    (
        get_fleet_role_volunteers_method,
        get_fleet_role_volunteers_path,
        get_fleet_role_volunteers_spec,
        get_fleet_role_volunteers,
    ),
    (
        post_fleet_role_volunteer_method,
        post_fleet_role_volunteer_path,
        post_fleet_role_volunteer_spec,
        create_fleet_role_volunteer,
    ),
    (
        delete_fleet_role_volunteer_method,
        delete_fleet_role_volunteer_path,
        delete_fleet_role_volunteer_spec,
        delete_fleet_role_volunteer,
    ),
    (
        patch_fleet_ship_volunteer_method,
        patch_fleet_ship_volunteer_path,
        patch_fleet_ship_volunteer_spec,
        assign_fleet_ship_volunteer_system,
    ),
    (
        get_fleet_ship_volunteers_method,
        get_fleet_ship_volunteers_path,
        get_fleet_ship_volunteers_spec,
        get_fleet_ship_volunteers,
    ),
    (
        delete_fleet_ship_volunteer_method,
        delete_fleet_ship_volunteer_path,
        delete_fleet_ship_volunteer_spec,
        delete_fleet_ship_volunteer,
    ),
    (
        get_fleet_refits_method,
        get_fleet_refits_path,
        get_fleet_refits_spec,
        get_fleet_refits,
    ),
    (
        post_fleet_refit_method,
        post_fleet_refit_path,
        post_fleet_refit_spec,
        create_fleet_refit,
    ),
    (
        delete_fleet_refit_method,
        delete_fleet_refit_path,
        delete_fleet_refit_spec,
        delete_fleet_refit,
    ),
    (
        get_fleet_composition_method,
        get_fleet_composition_path,
        get_fleet_composition_spec,
        get_fleet_composition,
    ),
    (
        get_fleet_kills_method,
        get_fleet_kills_path,
        get_fleet_kills_spec,
        get_fleet_kills,
    ),
    (
        get_fleet_fights_method,
        get_fleet_fights_path,
        get_fleet_fights_spec,
        get_fleet_fights,
    ),
    (
        get_fleet_fight_report_method,
        get_fleet_fight_report_path,
        get_fleet_fight_report_spec,
        get_fleet_fight_report,
    ),
    (
        post_fleet_battle_segment_method,
        post_fleet_battle_segment_path,
        post_fleet_battle_segment_spec,
        create_fleet_battle_segment,
    ),
    (
        delete_fleet_battle_segment_method,
        delete_fleet_battle_segment_path,
        delete_fleet_battle_segment_spec,
        delete_fleet_battle_segment,
    ),
    (
        post_fleet_fights_merge_method,
        post_fleet_fights_merge_path,
        post_fleet_fights_merge_spec,
        merge_fleet_fights,
    ),
    (
        post_fleet_fights_split_method,
        post_fleet_fights_split_path,
        post_fleet_fights_split_spec,
        split_fleet_fights,
    ),
    (
        delete_fleet_fights_edit_method,
        delete_fleet_fights_edit_path,
        delete_fleet_fights_edit_spec,
        undo_fleet_fights_edit,
    ),
    (
        delete_fleet_fights_edits_method,
        delete_fleet_fights_edits_path,
        delete_fleet_fights_edits_spec,
        reset_fleet_fights,
    ),
    (
        get_fleet_supply_method,
        get_fleet_supply_path,
        get_fleet_supply_spec,
        get_fleet_supply,
    ),
    (
        get_fleet_fitting_access_method,
        get_fleet_fitting_access_path,
        get_fleet_fitting_access_spec,
        get_fleet_fitting_access,
    ),
    (
        get_fleet_my_pilots_method,
        get_fleet_my_pilots_path,
        get_fleet_my_pilots_spec,
        get_fleet_my_pilots,
    ),
    (
        put_fleet_my_ship_volunteers_method,
        put_fleet_my_ship_volunteers_path,
        put_fleet_my_ship_volunteers_spec,
        set_my_ship_volunteers,
    ),
    (
        post_fleet_fitting_method,
        post_fleet_fitting_path,
        post_fleet_fitting_spec,
        create_fleet_fitting,
    ),
    (
        delete_fleet_fitting_method,
        delete_fleet_fitting_path,
        delete_fleet_fitting_spec,
        delete_fleet_fitting,
    ),
    (
        get_fleet_missing_signups_method,
        get_fleet_missing_signups_path,
        get_fleet_missing_signups_spec,
        get_fleet_missing_signups,
    ),
    (
        post_fleet_missing_signups_nudge_method,
        post_fleet_missing_signups_nudge_path,
        post_fleet_missing_signups_nudge_spec,
        nudge_fleet_missing_signups,
    ),
    (
        get_fleet_my_srp_method,
        get_fleet_my_srp_path,
        get_fleet_my_srp_spec,
        get_fleet_my_srp,
    ),
    (
        get_fleet_participants_method,
        get_fleet_participants_path,
        get_fleet_participants_spec,
        get_fleet_participants,
    ),
    (
        get_fleet_mining_method,
        get_fleet_mining_path,
        get_fleet_mining_spec,
        get_fleet_mining,
    ),
    (
        get_fleet_public_kills_method,
        get_fleet_public_kills_path,
        get_fleet_public_kills_spec,
        get_fleet_public_kills,
    ),
    (
        get_fleet_my_pilot_locations_method,
        get_fleet_my_pilot_locations_path,
        get_fleet_my_pilot_locations_spec,
        get_fleet_my_pilot_locations,
    ),
    (get_fleet_method, get_fleet_path, get_fleet_spec, get_fleet),
    (patch_fleet_method, patch_fleet_path, patch_fleet_spec, update_fleet),
    (
        post_fleet_copy_method,
        post_fleet_copy_path,
        post_fleet_copy_spec,
        copy_fleet_to_date,
    ),
    (
        post_fleet_tracking_method,
        post_fleet_tracking_path,
        post_fleet_tracking_spec,
        start_fleet,
    ),
    (
        delete_fleet_method,
        delete_fleet_path,
        delete_fleet_spec,
        delete_fleet_by_id,
    ),
    (
        post_refresh_fleet_motd_method,
        post_refresh_fleet_motd_path,
        post_refresh_fleet_motd_spec,
        refresh_fleet_motd,
    ),
    (
        post_fleet_pre_ping_method,
        post_fleet_pre_ping_path,
        post_fleet_pre_ping_spec,
        send_pre_ping,
    ),
    (
        get_fleet_mails_method,
        get_fleet_mails_path,
        get_fleet_mails_spec,
        get_fleet_mails,
    ),
    (
        post_fleet_mail_method,
        post_fleet_mail_path,
        post_fleet_mail_spec,
        post_fleet_mail,
    ),
    (
        post_fleet_mail_retry_method,
        post_fleet_mail_retry_path,
        post_fleet_mail_retry_spec,
        post_fleet_mail_retry,
    ),
    (
        get_fleet_aar_draft_method,
        get_fleet_aar_draft_path,
        get_fleet_aar_draft_spec,
        get_fleet_aar_draft,
    ),
    (
        get_fleet_aar_method,
        get_fleet_aar_path,
        get_fleet_aar_spec,
        get_fleet_aar,
    ),
    (
        put_fleet_aar_method,
        put_fleet_aar_path,
        put_fleet_aar_spec,
        put_fleet_aar,
    ),
    (
        post_fleet_aar_image_method,
        post_fleet_aar_image_path,
        post_fleet_aar_image_spec,
        post_fleet_aar_image,
    ),
    (
        post_fleet_aar_battle_report_method,
        post_fleet_aar_battle_report_path,
        post_fleet_aar_battle_report_spec,
        post_fleet_aar_battle_report,
    ),
    (
        get_fleet_media_method,
        get_fleet_media_path,
        get_fleet_media_spec,
        get_fleet_media,
    ),
    (
        delete_fleet_media_method,
        delete_fleet_media_path,
        delete_fleet_media_spec,
        delete_fleet_media,
    ),
    (
        post_fleet_log_link_method,
        post_fleet_log_link_path,
        post_fleet_log_link_spec,
        post_fleet_log_link,
    ),
    (
        post_fleet_media_request_method,
        post_fleet_media_request_path,
        post_fleet_media_request_spec,
        post_fleet_media_request,
    ),
    (
        post_fleet_screenshot_upload_method,
        post_fleet_screenshot_upload_path,
        post_fleet_screenshot_upload_spec,
        post_fleet_screenshot_upload,
    ),
    (
        post_fleet_screenshots_method,
        post_fleet_screenshots_path,
        post_fleet_screenshots_spec,
        post_fleet_screenshots,
    ),
    (
        post_fleet_video_method,
        post_fleet_video_path,
        post_fleet_video_spec,
        post_fleet_video,
    ),
    (
        get_fleet_scouting_method,
        get_fleet_scouting_path,
        get_fleet_scouting_spec,
        get_fleet_scouting,
    ),
    (
        get_fleet_scouting_pilots_method,
        get_fleet_scouting_pilots_path,
        get_fleet_scouting_pilots_spec,
        get_fleet_scouting_pilots,
    ),
    (
        post_fleet_scouting_method,
        post_fleet_scouting_path,
        post_fleet_scouting_spec,
        post_fleet_scouting,
    ),
    (
        post_fleet_scouting_claim_method,
        post_fleet_scouting_claim_path,
        post_fleet_scouting_claim_spec,
        post_fleet_scouting_claim,
    ),
    (
        post_fleet_scouting_report_method,
        post_fleet_scouting_report_path,
        post_fleet_scouting_report_spec,
        post_fleet_scouting_report,
    ),
    (
        delete_fleet_scouting_method,
        delete_fleet_scouting_path,
        delete_fleet_scouting_spec,
        delete_fleet_scouting,
    ),
    (
        delete_fleet_scouting_claim_method,
        delete_fleet_scouting_claim_path,
        delete_fleet_scouting_claim_spec,
        delete_fleet_scouting_claim,
    ),
    (
        post_scouting_discord_claim_method,
        post_scouting_discord_claim_path,
        post_scouting_discord_claim_spec,
        post_scouting_discord_claim,
    ),
    *coming_routes,
    *coming_discord_routes,
)


__all__ = ["_ROUTES"]
