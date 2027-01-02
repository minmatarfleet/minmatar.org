// What the /mcp/ page lists: the capability groups, their tools, and which
// groups each role gets. The names are the pilot MCP's tools
// (backend/agent_access/pilot.py). testing/pages/mcp_page.test.ts checks them,
// and each role's access, against testing/contracts/agent_pilot_tools.json,
// which a backend test writes from the real tools.

export const GROUP_TOOLS = {
    account: ['whoami', 'get_rules'],
    fleets: ['list_fleets', 'get_fleet', 'list_battle_reports', 'answer_fleet', 'analyze_combat_log', 'make_battle_report', 'schedule_fleet', 'set_fleet_ships', 'sort_fleet_fights', 'change_fleet_commanders', 'send_fleet_ping', 'cancel_fleet', 'write_fleet_report'],
    ships: ['get_my_characters', 'check_readiness', 'list_doctrines', 'get_doctrine', 'get_fitting', 'plan_training', 'change_my_characters'],
    srp: ['check_srp', 'list_srp_requests', 'claim_srp'],
    tribes: ['get_tribe', 'apply_to_tribe', 'volunteer_as_chief', 'leave_or_remove_member'],
    corporations: ['get_corporation', 'apply_to_corporation'],
    freight: ['quote_freight', 'appraise_buyback', 'order_from_buyback'],
    industry: ['plan_industry_job', 'quote_invention', 'list_industry_facilities', 'get_system_industry', 'get_refine_rate', 'list_industry_orders', 'get_industry_order', 'get_product', 'take_industry_work', 'save_build_plan', 'ask_a_refiner'],
    market: ['get_market', 'get_lp', 'change_market_order', 'order_lp'],
    structures: ['list_structures', 'list_timers', 'get_intel', 'get_affiliations', 'add_timer', 'report_structure', 'suggest_location', 'share_intel'],
    campaigns: ['get_campaign', 'report_campaign_system', 'start_gang'],
    learning: ['get_learning', 'find_a_mentor', 'book_a_class', 'teach_a_class'],
    tasks: ['get_my_tasks', 'act_on_task', 'change_my_preferences', 'open_help_ticket', 'search_site'],
    applicants: ['list_group_applicants', 'decide_tribe_application', 'invite_to_group', 'change_group_rank'],
    group_page: ['change_group_page', 'change_group_requirement', 'change_group_event'],
    tribe_chiefs: ['change_tribe_chief'],
    group_channels: ['set_group_channel', 'change_group_rules'],
    posts: ['write_site_post'],
    team: ['list_team_tasks', 'give_task', 'run_project'],
    surveys: ['get_survey_results', 'change_survey'],
    scouting: ['work_intel_task', 'change_intel_records', 'change_timer'],
    campaigning: ['change_campaign_details', 'change_campaign_plan', 'write_commander_order', 'publish_commander_order', 'change_campaign_people', 'change_campaign_status'],
    affiliations: ['change_standing', 'save_group_record'],
    main_alliances: ['set_main_alliance', 'change_coalition'],
    prices: ['change_freight', 'change_srp_amount', 'change_buyback', 'change_lp_price'],
    supply: ['change_product_strategy', 'change_delivery_location'],
    orders: ['place_industry_order', 'cancel_industry_order'],
    places: ['decide_location', 'change_location'],
    requests: ['list_requests', 'send_request', 'withdraw_request'],
    stocking: ['change_market_tracking'],
    settings: ['find_settings', 'get_settings'],
    lessons: ['change_class', 'decide_mentor', 'change_guide', 'change_certificate', 'change_certificate_award'],
    curation: ['change_post_tag', 'change_creator_item'],
    upkeep: ['change_help_category', 'change_task_rule', 'message_pilots_to_reconnect'],
    calendars: ['change_fleet_feed'],
    corporation: ['list_corporation_members', 'corp_trial_tasks', 'corp_leave_tasks', 'corp_application_tasks', 'corp_activity_review', 'corp_likely_dual_citizens', 'change_pilot_leave', 'make_alumni', 'flag_dual_citizen'],
    corporation_page: ['change_corporation_page', 'change_corporation_requirement', 'change_corporation_reddit_post', 'refresh_corporation'],
    corporation_applicants: ['decline_corporation_application'],
    corporation_discord: ['get_corporation_discord', 'invite_to_corporation_discord'],
    trials: ['promote_trial_member'],
    departures: ['answer_departures'],
    recruit_scout: ['track_scout_reply'],
    alliance: ['list_corporations'],
    doctrines: ['list_doctrines', 'get_doctrine', 'list_fittings', 'get_fitting', 'list_change_requests', 'set_fitting_tags'],
    proposals: ['propose_fitting', 'propose_fitting_change', 'propose_refit', 'propose_module_substitution', 'propose_doctrine', 'propose_doctrine_change', 'propose_retirement', 'withdraw_proposal'],
    skillsets: ['change_skillset'],
    readiness: ['review_change_request'],
    discord: ['read_messages', 'list_active_threads', 'send_message', 'create_thread', 'add_thread_members', 'close_help_ticket', 'find_corporation_ceo', 'get_channel_settings', 'create_channel', 'edit_channel', 'set_channel_permissions', 'create_role', 'edit_role'],
    esi: ['list_characters', 'esi_get', 'esi_post'],
    reddit: ['list_new', 'search', 'get_post'],
    media: ['list_pending', 'add_review', 'draft_post', 'draft_story', 'list_schedule', 'post_stats', 'start_footage_upload', 'find_footage', 'describe_footage'],
} as const

export type McpGroup = keyof typeof GROUP_TOOLS

export const ADMIN_GROUPS: readonly McpGroup[] = ['discord', 'esi', 'reddit', 'media']

// What every member gets, after 'account'.
const MEMBER_GROUPS: readonly McpGroup[] = ['fleets', 'ships', 'srp', 'tribes', 'corporations', 'freight', 'industry', 'market', 'structures', 'campaigns', 'learning', 'tasks', 'requests', 'posts']

export type McpPersona = 'member' | 'chief' | 'people' | 'recruiter' | 'director' | 'executor' | 'proposer' | 'readiness' | 'diplomat' | 'recon' | 'campaign' | 'pricing' | 'supply' | 'market' | 'thinkspeak' | 'superuser'

export const PERSONA_GROUPS: Record<McpPersona, readonly McpGroup[]> = {
    member: ['account', ...MEMBER_GROUPS],
    chief: ['account', 'applicants', 'group_page', 'team', ...MEMBER_GROUPS],
    people: ['account', 'tribes', 'tribe_chiefs', ...MEMBER_GROUPS.filter((group) => group !== 'tribes')],
    recruiter: ['account', 'corporations', 'corporation_applicants', ...MEMBER_GROUPS.filter((group) => group !== 'corporations')],
    director: ['account', 'team', 'corporation', 'corporation_page', 'corporation_applicants', 'corporation_discord', 'trials', ...MEMBER_GROUPS],
    executor: ['account', 'team', 'alliance', 'trials', 'departures', ...MEMBER_GROUPS],
    proposer: ['account', 'team', 'doctrines', 'proposals', 'skillsets', ...MEMBER_GROUPS],
    readiness: ['account', 'team', 'readiness', 'applicants', 'group_page', 'doctrines', ...MEMBER_GROUPS],
    // The third group starts open.
    diplomat: ['account', 'structures', 'affiliations', 'main_alliances', ...MEMBER_GROUPS.filter((group) => group !== 'structures')],
    recon: ['account', 'structures', 'scouting', 'affiliations', ...MEMBER_GROUPS.filter((group) => group !== 'structures')],
    campaign: ['account', 'campaigns', 'campaigning', ...MEMBER_GROUPS.filter((group) => group !== 'campaigns')],
    pricing: ['account', 'prices', 'places', 'settings', ...MEMBER_GROUPS],
    supply: ['account', 'industry', 'orders', 'supply', ...MEMBER_GROUPS.filter((group) => group !== 'industry')],
    market: ['account', 'market', 'stocking', 'orders', 'settings', ...MEMBER_GROUPS.filter((group) => group !== 'market')],
    thinkspeak: ['account', 'learning', 'lessons', 'curation', 'settings', ...MEMBER_GROUPS.filter((group) => group !== 'learning')],
    superuser: ['account', 'team', 'applicants', 'group_page', 'tribe_chiefs', 'group_channels', 'corporation', 'corporation_page', 'corporation_applicants', 'corporation_discord', 'trials', 'departures', 'recruit_scout', 'alliance', 'doctrines', 'proposals', 'skillsets', 'readiness', 'surveys', 'affiliations', 'main_alliances', 'scouting', 'campaigning', 'prices', 'supply', 'orders', 'places', 'stocking', 'settings', 'lessons', 'curation', 'upkeep', 'calendars', ...MEMBER_GROUPS, 'discord', 'esi', 'reddit', 'media'],
}
