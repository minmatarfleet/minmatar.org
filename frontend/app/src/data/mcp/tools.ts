// What the /mcp/ page lists: the capability groups, their tools, and which
// groups each role gets. The names are the pilot MCP's tools
// (backend/agent_access/pilot.py). testing/pages/mcp_page.test.ts checks them,
// and each role's access, against testing/contracts/agent_pilot_tools.json,
// which a backend test writes from the real tools.

export const GROUP_TOOLS = {
    account: ['whoami', 'get_rules'],
    fleets: ['list_fleets', 'get_fleet', 'list_battle_reports', 'answer_fleet', 'analyze_combat_log', 'make_battle_report', 'schedule_fleet', 'set_fleet_ships', 'sort_fleet_fights', 'change_fleet_commanders'],
    ships: ['get_my_characters', 'check_readiness', 'list_doctrines', 'get_doctrine', 'get_fitting', 'plan_training'],
    srp: ['check_srp', 'list_srp_requests'],
    tribes: ['get_tribe'],
    corporations: ['get_corporation'],
    freight: ['quote_freight', 'appraise_buyback'],
    industry: ['plan_industry_job', 'quote_invention', 'list_industry_facilities', 'get_system_industry', 'get_refine_rate', 'list_industry_orders', 'get_industry_order', 'get_product'],
    market: ['get_market', 'get_lp'],
    structures: ['list_structures', 'list_timers', 'get_intel', 'get_affiliations', 'add_timer', 'report_structure', 'suggest_location', 'share_intel'],
    campaigns: ['get_campaign'],
    learning: ['get_learning', 'find_a_mentor', 'book_a_class', 'teach_a_class'],
    tasks: ['get_my_tasks', 'act_on_task', 'change_my_preferences', 'open_help_ticket', 'search_site'],
    posts: ['write_site_post'],
    team: ['list_team_tasks', 'give_task', 'run_project'],
    applicants: ['list_group_applicants'],
    group_channels: ['set_group_channel'],
    surveys: ['get_survey_results', 'change_survey'],
    scouting: ['work_intel_task', 'change_intel_records'],
    affiliations: ['change_standing', 'save_group_record'],
    prices: ['change_freight', 'change_srp_amount'],
    places: ['decide_location', 'change_location'],
    requests: ['list_requests', 'send_request', 'withdraw_request'],
    stocking: ['change_market_tracking'],
    settings: ['find_settings', 'get_settings'],
    lessons: ['change_class', 'decide_mentor', 'change_guide', 'change_certificate', 'change_certificate_award'],
    curation: ['change_post_tag', 'change_creator_item'],
    upkeep: ['change_help_category', 'change_task_rule', 'message_pilots_to_reconnect'],
    corporation: ['list_corporation_members', 'corp_trial_tasks', 'corp_leave_tasks', 'corp_application_tasks'],
    alliance: ['list_corporations'],
    doctrines: ['list_doctrines', 'get_doctrine', 'list_fittings', 'get_fitting', 'list_change_requests', 'set_fitting_tags'],
    proposals: ['propose_fitting', 'propose_fitting_change', 'propose_refit', 'propose_module_substitution', 'propose_doctrine', 'propose_doctrine_change', 'withdraw_proposal'],
    readiness: ['review_change_request'],
    discord: ['read_messages', 'list_active_threads', 'send_message', 'create_thread', 'add_thread_members', 'close_help_ticket', 'find_corporation_ceo', 'get_channel_settings', 'create_channel', 'edit_channel', 'set_channel_permissions', 'create_role', 'edit_role'],
    esi: ['list_characters', 'esi_get', 'esi_post'],
    reddit: ['list_new', 'search', 'get_post'],
    media: ['list_pending', 'add_review', 'draft_post', 'draft_story', 'list_schedule', 'post_stats'],
} as const

export type McpGroup = keyof typeof GROUP_TOOLS

export const ADMIN_GROUPS: readonly McpGroup[] = ['discord', 'esi', 'reddit', 'media']

// What every member gets, after 'account'.
const MEMBER_GROUPS: readonly McpGroup[] = ['fleets', 'ships', 'srp', 'tribes', 'corporations', 'freight', 'industry', 'market', 'structures', 'campaigns', 'learning', 'tasks', 'posts']

export type McpPersona = 'member' | 'director' | 'executor' | 'proposer' | 'readiness' | 'diplomat' | 'recon' | 'pricing' | 'market' | 'thinkspeak' | 'superuser'

export const PERSONA_GROUPS: Record<McpPersona, readonly McpGroup[]> = {
    member: ['account', ...MEMBER_GROUPS],
    director: ['account', 'team', 'corporation', ...MEMBER_GROUPS],
    executor: ['account', 'team', 'alliance', ...MEMBER_GROUPS],
    proposer: ['account', 'team', 'doctrines', 'proposals', ...MEMBER_GROUPS],
    readiness: ['account', 'team', 'readiness', 'applicants', 'doctrines', ...MEMBER_GROUPS],
    // The third group starts open.
    diplomat: ['account', 'structures', 'affiliations', ...MEMBER_GROUPS.filter((group) => group !== 'structures')],
    recon: ['account', 'structures', 'scouting', ...MEMBER_GROUPS.filter((group) => group !== 'structures')],
    pricing: ['account', 'prices', 'requests', 'places', 'settings', ...MEMBER_GROUPS],
    market: ['account', 'market', 'stocking', 'settings', ...MEMBER_GROUPS.filter((group) => group !== 'market')],
    thinkspeak: ['account', 'learning', 'lessons', 'curation', 'settings', ...MEMBER_GROUPS.filter((group) => group !== 'learning')],
    superuser: ['account', 'team', 'applicants', 'group_channels', 'corporation', 'alliance', 'doctrines', 'proposals', 'readiness', 'surveys', 'affiliations', 'scouting', 'prices', 'requests', 'places', 'stocking', 'settings', 'lessons', 'curation', 'upkeep', ...MEMBER_GROUPS, 'discord', 'esi', 'reddit', 'media'],
}
