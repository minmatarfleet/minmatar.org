import type { CampaignChoices, CampaignCoordination, CampaignCoordinationPut, CampaignBattle, CampaignBattleReportLink, CampaignBattleStats, CampaignWar, CampaignStructureLoss, CampaignActivePilots, CampaignDiscordLink, CampaignRoles, CampaignRoleSuggestions, CampaignTimer, CampaignTimerToken, CampaignTimerTokenCreated,
    CampaignPeople,
    CampaignContent,
} from '@dtypes/api.minmatar.org'
import type {
    CampaignListItem,
    CampaignDetail,
    CampaignWeek,
    CampaignSystemSummary,
    CampaignFleet,
    CampaignLeaderboardRow,
    CampaignCorporationLeaderboardRow,
    CampaignLeaderboardMetric,
    CampaignLeaderboardPeriod,
    CampaignKillmail,
    CampaignKillmailOutcome,
    CampaignSite,
    CampaignRoster,
    CampaignReadiness,
    CampaignEnlistRequest,
    CampaignEnlistResponse,
    CampaignAdvantageRequest,
    CampaignAdvantageResponse,
    CampaignStructure,
    CampaignStructureAttachRequest,
    CampaignStructureOwnerCheck,
    CampaignStructureOwnerCheckRequest,
    UniverseEntityMatch,
    CorporationProject,
    CampaignSettings,
    CampaignCreate,
    CampaignPayoutCodes,
    CampaignPayoutCode,
    CampaignPayoutCodePut,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/campaigns`

export async function get_campaigns(access_token:string | false = false, status:string = '') {
    const params = status ? `?status=${encodeURIComponent(status)}` : ''

    return await api_request<CampaignListItem[]>(`${API_ENDPOINT}${params}`, {
        token: access_token,
        error: 'Error fetching campaigns',
    })
}

export async function get_campaign(slug:string, access_token:string | false = false) {
    return await api_request<CampaignDetail>(`${API_ENDPOINT}/${slug}`, {
        token: access_token,
        error: 'Error fetching campaign',
    })
}

export async function get_campaign_week(slug:string, access_token:string | false = false) {
    return await api_request<CampaignWeek>(`${API_ENDPOINT}/${slug}/week`, {
        token: access_token,
        error: 'Error fetching campaign week plan',
    })
}

export async function get_campaign_systems(slug:string, access_token:string | false = false) {
    return await api_request<CampaignSystemSummary[]>(`${API_ENDPOINT}/${slug}/systems`, {
        token: access_token,
        error: 'Error fetching campaign systems',
    })
}

export async function get_campaign_leaderboard(
    slug:string,
    access_token:string | false = false,
    metric:CampaignLeaderboardMetric = 'kills',
    period:CampaignLeaderboardPeriod = 'week',
    limit:number = 25,
) {
    const params = new URLSearchParams({
        metric: metric,
        period: period,
        limit: String(limit),
    })

    return await api_request<CampaignLeaderboardRow[]>(`${API_ENDPOINT}/${slug}/leaderboard?${params.toString()}`, {
        token: access_token,
        error: 'Error fetching campaign leaderboard',
    })
}

export async function get_campaign_corporation_leaderboard(
    slug:string,
    access_token:string | false = false,
    metric:CampaignLeaderboardMetric = 'kills',
    period:CampaignLeaderboardPeriod = 'week',
    limit:number = 25,
) {
    const params = new URLSearchParams({
        metric: metric,
        period: period,
        limit: String(limit),
    })

    return await api_request<CampaignCorporationLeaderboardRow[]>(`${API_ENDPOINT}/${slug}/leaderboard/corporations?${params.toString()}`, {
        token: access_token,
        error: 'Error fetching campaign corporation leaderboard',
    })
}

export async function get_campaign_killmails(
    slug:string,
    access_token:string | false = false,
    outcome:CampaignKillmailOutcome | '' = '',
    limit:number = 25,
    offset:number = 0,
) {
    const params = new URLSearchParams({ limit: String(limit) })
    if (outcome) params.set('outcome', outcome)
    if (offset > 0) params.set('offset', String(offset))

    return await api_request<CampaignKillmail[]>(`${API_ENDPOINT}/${slug}/killmails?${params.toString()}`, {
        token: access_token,
        error: 'Error fetching campaign killmails',
    })
}

export async function get_campaign_timers(slug:string, access_token:string | false = false) {
    return await api_request<CampaignTimer[]>(`${API_ENDPOINT}/${slug}/timers`, {
        token: access_token,
        error: 'Error fetching campaign timers',
    })
}

/** The campaign's timer API tokens (Settings > Timer API; managers). */
export async function get_campaign_timer_tokens(slug:string, access_token:string) {
    return await api_request<CampaignTimerToken[]>(`${API_ENDPOINT}/${slug}/timer-tokens`, {
        token: access_token,
        error: 'Error fetching timer API tokens',
    })
}

/** Mint a token for an ally or third party: the response is the only time `token` is sent. */
export async function create_campaign_timer_token(slug:string, access_token:string, party_id:number, label:string) {
    return await api_request<CampaignTimerTokenCreated>(`${API_ENDPOINT}/${slug}/timer-tokens`, {
        method: 'POST',
        token: access_token,
        body: { party_id, label },
        error: 'Error creating a timer API token',
    })
}

export async function get_campaign_war(slug:string, access_token:string | false = false) {
    return await api_request<CampaignWar>(`${API_ENDPOINT}/${slug}/war`, {
        token: access_token,
        error: 'Error fetching campaign war',
    })
}

/** The Battles tab's filters, as `GET /battles` and `GET /battles/stats` take them. */
export type CampaignBattleFilters = {
    /** "battle" (the default): five or more pilots a side; "kills": our smaller fights. */
    kind?:          CampaignBattle['kind'];
    /** "ours" (the default), "third_party" (never counted) or "all". */
    show?:          'ours' | 'third_party' | 'all';
    /** A tier by ISK we destroyed and those above it. */
    size?:          'all' | 'small' | 'medium' | 'large' | 'huge';
    /** Fought with any of these ally alliances. */
    with_alliance?: number[];
    system?:        number | null;
    /** An EVE date, YYYY-MM-DD. */
    day?:           string | null;
    npsi?:          boolean;
    report?:        boolean;
    multi_system?:  boolean;
    sort?:          'newest' | 'isk' | 'pilots';
}

type CampaignBattlesQuery = CampaignBattleFilters & {
    /** Also list third parties' fights in the campaign's area (the old `show=all`). */
    third_party?:   boolean;
    /** Rows to skip: a full page means there may be more. */
    offset?:        number;
}

/** The query string for `filters`, leaving out the API's defaults. */
export function battle_filter_params(filters: CampaignBattleFilters, params = new URLSearchParams()): URLSearchParams {
    if (filters.kind && filters.kind !== 'battle') params.set('kind', filters.kind)
    if (filters.show && filters.show !== 'ours') params.set('show', filters.show)
    if (filters.size && filters.size !== 'all') params.set('size', filters.size)
    for (const alliance_id of filters.with_alliance ?? []) params.append('with_alliance', String(alliance_id))
    if (filters.system) params.set('system', String(filters.system))
    if (filters.day) params.set('day', filters.day)
    if (filters.npsi) params.set('npsi', 'true')
    if (filters.report) params.set('report', 'true')
    if (filters.multi_system) params.set('multi_system', 'true')
    if (filters.sort && filters.sort !== 'newest') params.set('sort', filters.sort)
    return params
}

/** Without `query` the API's defaults: battles only, ours only, the first page. */
export async function get_campaign_battles(slug:string, access_token:string | false = false, limit:number = 50, query:CampaignBattlesQuery = {}) {
    const params = battle_filter_params(query, new URLSearchParams({ limit: String(limit) }))
    if (query.third_party && !query.show) params.set('show', 'all')
    if (query.offset) params.set('offset', String(query.offset))
    return await api_request<CampaignBattle[]>(`${API_ENDPOINT}/${slug}/battles?${params}`, {
        token: access_token,
        error: 'Error fetching campaign battles',
    })
}

/** The Battles tab's header for the battles `filters` show: counts, ISK, largest, per day and facets. */
export async function get_campaign_battle_stats(slug:string, access_token:string | false = false, filters:CampaignBattleFilters = {}) {
    return await api_request<CampaignBattleStats>(`${API_ENDPOINT}/${slug}/battles/stats?${battle_filter_params(filters)}`, {
        token: access_token,
        error: 'Error fetching campaign battle stats',
    })
}

export async function get_campaign_structure_losses(slug:string, access_token:string | false = false, limit:number = 3, offset:number = 0) {
    const params = new URLSearchParams({ limit: String(limit) })
    if (offset) params.set('offset', String(offset))
    return await api_request<CampaignStructureLoss[]>(`${API_ENDPOINT}/${slug}/structure-losses?${params}`, {
        token: access_token,
        error: 'Error fetching campaign structure losses',
    })
}

export async function get_campaign_active_pilots(slug:string, access_token:string | false = false) {
    return await api_request<CampaignActivePilots>(`${API_ENDPOINT}/${slug}/active-pilots`, {
        token: access_token,
        error: 'Error fetching campaign active pilots',
    })
}

export async function add_campaign_battle_report(slug:string, access_token:string, url:string) {
    return await api_request<CampaignBattle>(`${API_ENDPOINT}/${slug}/battles/reports`, {
        method: 'POST',
        token: access_token,
        body: { url },
        error: 'Error adding campaign battle report',
    })
}

/**
 * A battle's /brs report: made from the battle's systems and time on first
 * open. Throws with cause 403 when it doesn't exist yet and the pilot may not
 * make reports, 404 for a battle not in the campaign.
 */
export async function open_campaign_battle_report(slug:string, access_token:string, battle_id:number) {
    return await api_request<CampaignBattleReportLink>(`${API_ENDPOINT}/${slug}/battles/${battle_id}/report`, {
        method: 'POST',
        token: access_token,
    })
}

export async function remove_campaign_battle_report(slug:string, access_token:string, battle_id:number) {
    return await api_request<unknown>(`${API_ENDPOINT}/${slug}/battles/${battle_id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error removing campaign battle report',
    })
}

export async function get_campaign_sites(slug:string, access_token:string | false = false, limit:number = 25, offset:number = 0) {
    return await api_request<CampaignSite[]>(`${API_ENDPOINT}/${slug}/sites?limit=${limit}${offset > 0 ? `&offset=${offset}` : ''}`, {
        token: access_token,
        error: 'Error fetching campaign sites',
    })
}

export async function get_campaign_fleets(slug:string, access_token:string | false = false, limit:number = 25) {
    return await api_request<CampaignFleet[]>(`${API_ENDPOINT}/${slug}/fleets?limit=${limit}`, {
        token: access_token,
        error: 'Error fetching campaign fleets',
    })
}

export async function get_campaign_roster(slug:string, access_token:string | false = false) {
    return await api_request<CampaignRoster>(`${API_ENDPOINT}/${slug}/roster`, {
        token: access_token,
        error: 'Error fetching campaign roster',
    })
}

export async function get_campaign_readiness(access_token:string) {
    return await api_request<CampaignReadiness>(`${API_ENDPOINT}/readiness`, {
        token: access_token,
        error: 'Error fetching campaign character readiness',
    })
}

export async function enlist_campaign(slug:string, access_token:string, options:CampaignEnlistRequest = {}) {
    const body:CampaignEnlistRequest = {
        source: 'web',
        notify_gang_forming: true,
        notify_standing_fleet: true,
        notify_activity_nearby: false,
        digest_hour: 18,
        ...options,
    }

    return await api_request<CampaignEnlistResponse>(`${API_ENDPOINT}/${slug}/enlist`, {
        method: 'POST',
        token: access_token,
        body: body,
        error: 'Error fetching campaign enlistment',
    })
}

export async function leave_campaign(slug:string, access_token:string) {
    return await api_request<CampaignEnlistResponse>(`${API_ENDPOINT}/${slug}/enlist`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error fetching campaign enlistment',
    })
}

export async function include_campaign_character(slug:string, access_token:string, character_id:number) {
    return await api_request<unknown>(`${API_ENDPOINT}/${slug}/characters/${character_id}`, {
        method: 'PUT',
        token: access_token,
        error: 'Error fetching campaign character',
    })
}

export async function exclude_campaign_character(slug:string, access_token:string, character_id:number) {
    return await api_request<unknown>(`${API_ENDPOINT}/${slug}/characters/${character_id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error fetching campaign character',
    })
}

export async function report_campaign_advantage(
    slug:string,
    access_token:string,
    system_id:number,
    reading:CampaignAdvantageRequest,
) {
    return await api_request<CampaignAdvantageResponse>(`${API_ENDPOINT}/${slug}/systems/${system_id}/advantage`, {
        method: 'POST',
        token: access_token,
        body: reading,
        error: 'Error fetching campaign advantage reading',
    })
}

export async function search_campaign_entities(
    access_token:string,
    kind:'corporation' | 'alliance' | 'character',
    query:string,
) {
    const params = new URLSearchParams({ kind, q: query })
    return await api_request<UniverseEntityMatch[]>(`${API_ENDPOINT}/entities?${params}`, {
        token: access_token,
        error: 'Error fetching entity search',
    })
}

export async function check_campaign_structure_owner(
    slug:string,
    access_token:string,
    owner:CampaignStructureOwnerCheckRequest,
) {
    return await api_request<CampaignStructureOwnerCheck>(`${API_ENDPOINT}/${slug}/structures/owner-check`, {
        method: 'POST',
        token: access_token,
        body: owner,
        error: 'Error checking structure owner',
    })
}

export async function attach_campaign_structure(
    slug:string,
    access_token:string,
    structure:CampaignStructureAttachRequest,
) {
    return await api_request<CampaignStructure>(`${API_ENDPOINT}/${slug}/structures`, {
        method: 'POST',
        token: access_token,
        body: structure,
        error: 'Error fetching campaign structure',
    })
}

export async function get_campaign_projects(slug:string, access_token:string | false = false) {
    return await api_request<CorporationProject[]>(`${API_ENDPOINT}/${slug}/projects`, {
        token: access_token,
        error: 'Error fetching campaign projects',
    })
}

export async function attach_campaign_project(slug:string, access_token:string, project_id:string) {
    return await api_request<null>(`${API_ENDPOINT}/${slug}/projects`, {
        method: 'POST',
        token: access_token,
        body: { project_id: project_id },
        error: 'Error fetching campaign project',
    })
}

export async function get_campaign_settings(slug:string, access_token:string) {
    return await api_request<CampaignSettings>(`${API_ENDPOINT}/${slug}/settings`, {
        token: access_token,
        error: 'Error fetching campaign settings',
    })
}

export async function create_campaign(access_token:string, campaign:CampaignCreate) {
    return await api_request<{ slug:string }>(API_ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: campaign,
        error: 'Error creating campaign',
    })
}

/** One operator change: `path` is relative to the campaign (`/settings`, `/systems/3`, `/commander-order/draft`). */
export async function change_campaign(
    slug:string,
    access_token:string,
    method:'POST' | 'PATCH' | 'PUT' | 'DELETE',
    path:string,
    body?:unknown,
) {
    return await api_request<unknown>(`${API_ENDPOINT}/${slug}${path}`, {
        method,
        token: access_token,
        body,
        error: 'Error changing campaign',
    })
}

export async function get_campaign_payout_codes(access_token:string) {
    return await api_request<CampaignPayoutCodes>(`${API_ENDPOINT}/payout-codes`, {
        token: access_token,
        error: 'Error fetching payout codes',
    })
}

export async function set_campaign_payout_code(access_token:string, event_code:number, code:CampaignPayoutCodePut) {
    return await api_request<CampaignPayoutCode>(`${API_ENDPOINT}/payout-codes/${event_code}`, {
        method: 'PUT',
        token: access_token,
        body: code,
        error: 'Error saving payout code',
    })
}

export async function detach_campaign_project(slug:string, access_token:string, project_id:string) {
    return await api_request<null>(`${API_ENDPOINT}/${slug}/projects/${project_id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error fetching campaign project',
    })
}

export type { CampaignChoices, CampaignChoice } from '@dtypes/api.minmatar.org'

export async function get_campaign_choices(access_token:string) {
    return await api_request<CampaignChoices>(`${API_ENDPOINT}/choices`, {
        token: access_token,
        error: 'Error fetching campaign choices',
    })
}

/** The coordination Discord (admins only). `guild_id` lists another server's channels while one is being picked. */
export async function get_campaign_coordination(slug:string, access_token:string, guild_id:string = '') {
    const query = guild_id ? `?guild_id=${encodeURIComponent(guild_id)}` : ''
    return await api_request<CampaignCoordination>(`${API_ENDPOINT}/${slug}/coordination${query}`, {
        token: access_token,
        error: 'Error fetching campaign coordination',
    })
}

export async function put_campaign_coordination(slug:string, access_token:string, body:CampaignCoordinationPut) {
    return await api_request<CampaignCoordination>(`${API_ENDPOINT}/${slug}/coordination`, {
        method: 'PUT',
        token: access_token,
        body,
        error: 'Error saving campaign coordination',
    })
}

/** Browser URL that starts adding the bot to a server for the campaign (Discord code grant). */
export function campaign_discord_bot_connect_url(api_url:string, slug:string, purpose:'ours' | 'link', access_token:string) {
    return `${api_url}/api/campaigns/${slug}/discord/bot/connect?purpose=${purpose}&token=${encodeURIComponent(access_token)}`
}

/** The servers this viewer may edit: every one for managers, their own for a coordinator. */
export async function get_campaign_roles(slug:string, access_token:string) {
    return await api_request<CampaignRoles>(`${API_ENDPOINT}/${slug}/roles`, {
        token: access_token,
        error: 'Error fetching campaign roles',
    })
}

/** Who runs the campaign: diplomats for anyone, coordinators and FCs for its members. */
export async function get_campaign_people(slug:string, access_token:string) {
    return await api_request<CampaignPeople>(`${API_ENDPOINT}/${slug}/people`, {
        token: access_token,
        error: 'Error fetching the campaign people',
    })
}

/** The campaign's posts, its pin, and posts that could be attached (managers and Thinkspeak). */
export async function get_campaign_content(slug:string, access_token:string) {
    return await api_request<CampaignContent>(`${API_ENDPOINT}/${slug}/content`, {
        token: access_token,
        error: 'Error fetching the campaign news',
    })
}

/** Everyone on the campaign's own coordination server, with the character each most likely flies. */
export async function get_campaign_role_suggestions(slug:string, access_token:string) {
    return await api_request<CampaignRoleSuggestions>(`${API_ENDPOINT}/${slug}/roles/suggestions`, {
        token: access_token,
        error: 'Error fetching the coordination server members',
    })
}

export async function get_campaign_discord_links(slug:string, access_token:string) {
    return await api_request<CampaignDiscordLink[]>(`${API_ENDPOINT}/${slug}/discord-links`, {
        token: access_token,
        error: 'Error fetching campaign Discord servers',
    })
}
