import type { Corporation, CorporationType, CorporationInfo, CorporationMemberDetails, CorporationOpenApplication, AcademyGraduationPipeline, AcademyGraduationReviewRequest, CorporationDiscordSettings, DiscordAddableCorporation, CorporationDiscordInvitePreview, CorporationDiscordInvites, CorporationDiscordInvitesSent, CorporationMemberPromote, CorporationMemberStatus, CorporationMemberStatusAction, MemberInsights, CorporationPageText, CorporationPageTextUpdate, DiscordRoleMappingUpdate, DiscordMemberAccessUpdate, CorporationFleetFollows, CorporationFleetFollowUpdate, CorporationForwardingRules, CorporationForwardingRuleUpdate, CorporationForwardingPauseUpdate, CorporationMemberAccess, CorporationMemberStatusBulk, CorporationMemberStatusBulkAction, CorporationTakesApplications, CorporationActivityFocus, CorporationActivityFocusUpdate, CorporationRefresh, CorporationRefreshStatus, CorporationAffiliations } from '@dtypes/api.minmatar.org' // pragma: allowlist secret
import { discord_bot_pick_query, type DiscordBotPick } from '@helpers/discord_bot'
import { api_request, api_response, type ApiToken } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT =  `${import.meta.env.API_URL}/api/eveonline/corporations`

export async function get_all_corporations(corporation_type:CorporationType) {
    return await api_request<Corporation[]>(`${API_ENDPOINT}/corporations?corporation_type=${corporation_type}`, {
        error: 'Error fetching corporations',
    })
}

export async function get_corporation_by_id(access_token:string, id:number) {
    return await api_request<Corporation>(`${API_ENDPOINT}/corporations/${id}`, {
        token: access_token,
        error: 'Error fetching corporation',
    })
}

/** Signed in, the Discord link of a corporation-members-only server shows
 *  only to members of that corporation. An unknown corporation is null (the
 *  pages answer 404); other failures, a 502 included, still throw. */
export async function get_corporation_info(id:number, access_token?:ApiToken) {
    return await api_request<CorporationInfo | null>(`${API_ENDPOINT}/corporations/${id}/info`, {
        token: access_token,
        allow: [404],
        error: 'Error fetching corporation',
    })
}

export async function get_corporation_members(access_token: string, id: number) {
    const endpoint = `${API_ENDPOINT}/corporations/${id}/members`
    return await api_request<CorporationMemberDetails[] | null>(endpoint, {
        token: access_token,
        allow: [403, 404],
    })
}

export async function get_corporation_member_insights(access_token: string, id: number, character_id: number) {
    return await api_request<MemberInsights>(`${API_ENDPOINT}/corporations/${id}/members/${character_id}/insights`, {
        token: access_token,
        error: 'Error fetching member insights',
    })
}

/** Move a trial member to active (CEO, directors, executors). */
export async function promote_corporation_member(access_token: string, id: number, character_id: number) {
    return await api_request<CorporationMemberPromote>(`${API_ENDPOINT}/corporations/${id}/members/${character_id}/promote`, {
        method: 'POST',
        token: access_token,
        error: 'Error promoting member',
    })
}

/** Put a member on leave or make them alumni (CEO), or take them off leave
 * (CEO, directors, People team) or off alumni (CEO), by the rules in
 * `alliance/helpers/status_change.py`. `reason` is required for `alumni`: the CEO's
 * write-up, sent to the pilot on Discord. */
export async function set_corporation_member_status(access_token: string, id: number, character_id: number, action: CorporationMemberStatusAction, reason = '') {
    return await api_request<CorporationMemberStatus>(`${API_ENDPOINT}/corporations/${id}/members/${character_id}/status`, {
        method: 'POST',
        token: access_token,
        body: { action, reason },
        error: 'Error changing community status',
    })
}

/** The same changes for up to 50 members picked on the Members tab; each
 * permitted one is queued. */
export async function set_corporation_member_status_bulk(access_token: string, id: number, action: CorporationMemberStatusBulkAction, character_ids: number[]) {
    return await api_request<CorporationMemberStatusBulk>(`${API_ENDPOINT}/corporations/${id}/members/status/bulk`, {
        method: 'POST',
        token: access_token,
        body: { action, character_ids },
        error: 'Error changing community status',
    })
}

export async function get_corporation_id_by_slug(slug: string) {
    return await api_request<{ corporation_id: number, slug: string } | null>(`${API_ENDPOINT}/corporations/by-slug/${encodeURIComponent(slug)}`, {
        allow: [404],
    })
}

export async function get_corporation_member_access(access_token: string, id: number) {
    const endpoint = `${API_ENDPOINT}/corporations/${id}/members/access`
    return await api_request<CorporationMemberAccess | null>(endpoint, {
        token: access_token,
        allow: [403, 404],
    })
}

/** Opens or closes the corporation to new applications (CEO and directors).
 *  null when refused (403) or the corporation is gone (404); throws on other failures. */
export async function set_corporation_takes_applications(access_token: string, id: number, recruitment_active: boolean) {
    return await api_request<CorporationTakesApplications | null>(`${API_ENDPOINT}/corporations/${id}/takes_applications`, {
        method: 'PUT',
        token: access_token,
        body: { recruitment_active },
        allow: [403, 404],
    })
}

/** What the Members tab measures: PvP, mining or both (CEO and directors, #3266).
 *  null when refused (403) or the corporation is gone (404); throws on other failures. */
export async function set_corporation_activity_focus(access_token: string, id: number, activity_focus: CorporationActivityFocusUpdate['activity_focus']) {
    return await api_request<CorporationActivityFocus | null>(`${API_ENDPOINT}/corporations/${id}/activity_focus`, {
        method: 'PUT',
        token: access_token,
        body: { activity_focus },
        allow: [403, 404],
    })
}

export async function get_corporation_open_applications(access_token: string, id: number) {
    const endpoint = `${API_ENDPOINT}/corporations/${id}/applications/open`
    return await api_request<CorporationOpenApplication[] | null>(endpoint, {
        token: access_token,
        allow: [403, 404],
    })
}
/** The Academy's graduation pipeline; null when the viewer can't see it or
 *  the corporation isn't the Academy. */
export async function get_corporation_graduation(access_token: string, id: number) {
    return await api_request<AcademyGraduationPipeline | null>(`${API_ENDPOINT}/corporations/${id}/graduation`, {
        token: access_token,
        allow: [403, 404],
    })
}

/** Record a graduation decision. Resolves to the API status: 201 saved, 400 rejected. */
export async function post_corporation_graduation_review(access_token: string, id: number, body: AcademyGraduationReviewRequest) {
    const response = await api_response(`${API_ENDPOINT}/corporations/${id}/graduation/reviews`, {
        method: 'POST',
        token: access_token,
        body,
        allow: [400],
    })
    return response.status
}

/** Thrown for a 400: `message` is `too_long` or `profanity`; `field` names
 * the section, and `words` the profanity found. */
export class PageTextError extends Error {
    field: string
    words: string[]

    constructor(code: string, field: string = '', words: string[] = []) {
        super(code)
        this.field = field
        this.words = words
    }
}

/** The page's headline and sections, or null when the user can't edit them. */
export async function get_corporation_page_text(access_token: string, corporation_id: number) {
    return await api_request<CorporationPageText>(`${API_ENDPOINT}/corporations/${corporation_id}/page_text`, {
        token: access_token,
        allow: [403, 404],
    })
}

export async function update_corporation_page_text(
    access_token: string,
    corporation_id: number,
    payload: CorporationPageTextUpdate,
) {
    const response = await api_response(`${API_ENDPOINT}/corporations/${corporation_id}/page_text`, {
        method: 'PUT',
        token: access_token,
        body: payload,
        allow: [400],
    })
    if (response.status === 400) {
        const body = await response.json().catch(() => ({}))
        throw new PageTextError(body.detail ?? 'invalid', body.field ?? '', body.words ?? [])
    }
    return await response.json() as CorporationPageText
}

/** Put the corporation on an affiliation type's list, or take it off. */
export async function set_corporation_affiliation(
    access_token: string,
    corporation_id: number,
    affiliation_id: number,
    listed: boolean,
) {
    return await api_request<CorporationAffiliations>(
        `${API_ENDPOINT}/corporations/${corporation_id}/affiliations/${affiliation_id}`,
        { method: listed ? 'PUT' : 'DELETE', token: access_token },
    )
}

/** Thrown for a 400: `message` is the API's error code (e.g. `invite_expires`). */
export class DiscordInviteError extends Error {}

export class DiscordRoleError extends Error {}

async function discord_invite_request<T>(access_token: string, endpoint: string, method: string, invite_url?: string) {
    const response = await api_response(endpoint, {
        method,
        token: access_token,
        body: invite_url === undefined ? undefined : { invite_url },
        allow: [400],
    })
    if (response.status === 400) {
        const body = await response.json().catch(() => ({}))
        throw new DiscordInviteError(body.detail ?? 'invalid')
    }
    return await response.json() as T
}

/** The corporation's Discord server, or null when the user can't edit settings. */
export async function get_corporation_discord(access_token: string, corporation_id: number) {
    return await api_request<CorporationDiscordSettings>(`${API_ENDPOINT}/corporations/${corporation_id}/discord`, {
        token: access_token,
        allow: [403, 404],
    })
}

/** What Discord says about an invite, without saving it. */
export async function check_corporation_discord(access_token: string, corporation_id: number, invite_url: string) {
    return await discord_invite_request<CorporationDiscordInvitePreview>(
        access_token, `${API_ENDPOINT}/corporations/${corporation_id}/discord/check`, 'POST', invite_url,
    )
}

export async function update_corporation_discord(access_token: string, corporation_id: number, invite_url: string) {
    return await discord_invite_request<CorporationDiscordSettings>(
        access_token, `${API_ENDPOINT}/corporations/${corporation_id}/discord`, 'PUT', invite_url,
    )
}

export async function remove_corporation_discord(access_token: string, corporation_id: number) {
    return await discord_invite_request<CorporationDiscordSettings>(
        access_token, `${API_ENDPOINT}/corporations/${corporation_id}/discord`, 'DELETE',
    )
}

/** Map existing Discord roles. The bot adds and removes only these. */
export async function save_corporation_discord_roles(
    access_token: string,
    corporation_id: number,
    mappings: DiscordRoleMappingUpdate['mappings'],
    // Left out, the server keeps the current setting.
    strip_on_leave?: boolean,
    // One left out is kept as it is.
    corporations: DiscordRoleMappingUpdate['corporations'] = [],
) {
    const body: DiscordRoleMappingUpdate = { mappings, corporations, ...(strip_on_leave === undefined ? {} : { strip_on_leave }) }
    const response = await api_response(
        `${API_ENDPOINT}/corporations/${corporation_id}/discord/roles`,
        { method: 'PUT', token: access_token, body, allow: [400] },
    )
    if (response.status === 400) {
        const body = await response.json().catch(() => ({}))
        throw new DiscordRoleError(body.detail ?? 'invalid')
    }
    return await response.json() as CorporationDiscordSettings
}

/** The corporations that can be added to this one's Discord (#4236), the ones this person leads first. */
export async function get_discord_addable_corporations(access_token: string, corporation_id: number) {
    return await api_request<DiscordAddableCorporation[]>(`${API_ENDPOINT}/corporations/${corporation_id}/discord/corporations`, {
        token: access_token,
    })
}

async function discord_setup_request(access_token: string, endpoint: string, body: object) {
    const response = await api_response(endpoint, { method: 'POST', token: access_token, body, allow: [400] })
    if (response.status === 400) {
        const refused = await response.json().catch(() => ({}))
        throw new DiscordRoleError(refused.detail ?? 'invalid')
    }
    return await response.json() as CorporationDiscordSettings
}

/** Add another corporation to this one's Discord. Its CEO is asked, unless this person leads both. */
export async function add_discord_corporation(access_token: string, corporation_id: number, added_id: number, role_id: string | null) {
    return await discord_setup_request(
        access_token, `${API_ENDPOINT}/corporations/${corporation_id}/discord/corporations`, { corporation_id: added_id, role_id },
    )
}

/** Answer another corporation that added this one to its Discord. */
export async function answer_discord_offer(access_token: string, corporation_id: number, offer_id: number, accept: boolean) {
    return await discord_setup_request(
        access_token, `${API_ENDPOINT}/corporations/${corporation_id}/discord/offers/${offer_id}`, { accept },
    )
}

/** When the corporation was last read from ESI (CEO and directors). Throws on 403/404. */
export async function get_corporation_refresh(access_token: string, corporation_id: number) {
    const response = await api_response(
        `${API_ENDPOINT}/corporations/${corporation_id}/refresh`,
        { token: access_token, allow: [403, 404] },
    )
    if (response.status === 403) throw new Error('Not authorised')
    if (!response.ok) throw new Error(`Refresh status not loaded (${response.status})`)
    return await response.json() as CorporationRefreshStatus
}

/** Queue a refresh of the corporation from ESI (CEO and directors). `queued` is false while the last
 *  refresh is inside its cooldown. Throws on 403/404 and other errors. */
export async function refresh_corporation(access_token: string, corporation_id: number) {
    const response = await api_response(
        `${API_ENDPOINT}/corporations/${corporation_id}/refresh`,
        { method: 'POST', token: access_token, allow: [403, 404] },
    )
    if (!response.ok) throw new Error(`Refresh not queued (${response.status})`)
    return await response.json() as CorporationRefresh
}

/** Queue a fresh read of the server's roles. The form keeps the roles it already has. */
export async function refresh_corporation_discord_roles(access_token: string, corporation_id: number) {
    const response = await api_response(
        `${API_ENDPOINT}/corporations/${corporation_id}/discord/roles/refresh`,
        { method: 'POST', token: access_token, allow: [400] },
    )
    if (response.status === 400) {
        const body = await response.json().catch(() => ({}))
        throw new DiscordRoleError(body.detail ?? 'invalid')
    }
    return await response.json() as CorporationDiscordSettings
}

/** A send the server refused; ``code`` names why (#3639). */
export class DiscordMemberInviteError extends Error {}

/** Who isn't on the corporation's Discord, and the invites sent to them. */
export async function get_corporation_discord_invites(access_token: string, corporation_id: number) {
    return await api_request<CorporationDiscordInvites>(`${API_ENDPOINT}/corporations/${corporation_id}/discord/invites`, {
        token: access_token,
        allow: [403, 404],
    })
}

/** Have the bot DM the picked people a link to the server. */
export async function send_corporation_discord_invites(access_token: string, corporation_id: number, user_ids: number[], note: string) {
    const response = await api_response(
        `${API_ENDPOINT}/corporations/${corporation_id}/discord/invites`,
        { method: 'POST', token: access_token, body: { user_ids, note }, allow: [400] },
    )
    if (response.status === 400) {
        const body = await response.json().catch(() => ({}))
        throw new DiscordMemberInviteError(body.detail ?? 'invalid')
    }
    return await response.json() as CorporationDiscordInvitesSent
}

/** Queue a fresh read of who is on the server; false when it was read too recently. */
export async function refresh_corporation_discord_invites(access_token: string, corporation_id: number) {
    const response = await api_response(
        `${API_ENDPOINT}/corporations/${corporation_id}/discord/invites/refresh`,
        { method: 'POST', token: access_token, allow: [400] },
    )
    // A 400 is a disconnected bot: the page reads the list again and says so.
    if (response.status === 400) return true
    return (await response.json() as { queued: boolean }).queued
}

async function discord_member_request(access_token: string, endpoint: string, method: string, body?: unknown) {
    const response = await api_response(
        `${API_ENDPOINT}/corporations/${endpoint}`,
        { method, token: access_token, ...(body === undefined ? {} : { body }), allow: [400] },
    )
    if (response.status === 400) {
        const detail = await response.json().catch(() => ({}))
        throw new DiscordRoleError(detail.detail ?? 'invalid')
    }
    return await response.json() as CorporationDiscordSettings
}

/** Remove people who aren't in the corporation or alliance, with exemptions. */
export async function save_corporation_discord_members(access_token: string, corporation_id: number, payload: DiscordMemberAccessUpdate) {
    return await discord_member_request(access_token, `${corporation_id}/discord/members`, 'PUT', payload)
}

/** Move someone from the pending removal list to the exemptions. */
export async function keep_corporation_discord_member(access_token: string, corporation_id: number, discord_id: string) {
    return await discord_member_request(access_token, `${corporation_id}/discord/members/exempt`, 'POST', { discord_id })
}

/** Let a paused pass (many removals at once) go ahead. */
export async function approve_corporation_discord_members(access_token: string, corporation_id: number) {
    return await discord_member_request(access_token, `${corporation_id}/discord/members/approve`, 'POST')
}

/** Let a paused pass (many pilots losing all their roles at once) go ahead. */
export async function approve_corporation_discord_role_strip(access_token: string, corporation_id: number) {
    return await discord_member_request(access_token, `${corporation_id}/discord/roles/strip/approve`, 'POST')
}

/** Browser URL that starts adding the bot (Discord's install page, then back to Settings). */
export function corporation_discord_bot_connect_url(api_url: string, corporation_id: number, code: string, pick: DiscordBotPick = {}) {
    return `${api_url}/api/eveonline/corporations/corporations/${corporation_id}/discord/bot/connect` +
        `?code=${encodeURIComponent(code)}${discord_bot_pick_query(pick)}`
}

/** Stop using the bot; the pasted link, if any, becomes the page's Discord again. */
export async function disconnect_corporation_discord_bot(access_token: string, corporation_id: number) {
    return await discord_invite_request<CorporationDiscordSettings>(
        access_token, `${API_ENDPOINT}/corporations/${corporation_id}/discord/bot`, 'DELETE',
    )
}

/** Ask the bot to set up its invite again (after the server fixed its permissions). */
export async function retry_corporation_discord_bot(access_token: string, corporation_id: number) {
    return await discord_invite_request<CorporationDiscordSettings>(
        access_token, `${API_ENDPOINT}/corporations/${corporation_id}/discord/bot/refresh`, 'POST',
    )
}

/** A fleet pings save or removal the backend refused, with its error code. */
export class FleetFollowError extends Error {}

async function fleet_follow_request(access_token: string, endpoint: string, method: string, body?: CorporationFleetFollowUpdate) {
    const response = await api_response(endpoint, { method, token: access_token, body, allow: [400, 403, 404] })
    if (!response.ok) {
        const detail = await response.json().then((json) => json.detail).catch(() => null)
        throw new FleetFollowError(detail ?? `HTTP ${response.status}`)
    }
    return await response.json() as CorporationFleetFollows
}

/** Settings > Fleet pings: the tribe groups whose fleet posts go to the corporation's Discord. */
export async function get_corporation_fleet_follows(access_token: string, corporation_id: number) {
    return await fleet_follow_request(access_token, `${API_ENDPOINT}/corporations/${corporation_id}/discord/fleet-follows`, 'GET')
}

/** Ask to follow a group in a channel; a group chief approves it. */
export async function save_corporation_fleet_follow(access_token: string, corporation_id: number, tribe_group_id: number, channel_id: string) {
    return await fleet_follow_request(
        access_token,
        `${API_ENDPOINT}/corporations/${corporation_id}/discord/fleet-follows/${tribe_group_id}`,
        'PUT',
        { channel_id },
    )
}

export async function remove_corporation_fleet_follow(access_token: string, corporation_id: number, tribe_group_id: number) {
    return await fleet_follow_request(
        access_token,
        `${API_ENDPOINT}/corporations/${corporation_id}/discord/fleet-follows/${tribe_group_id}`,
        'DELETE',
    )
}

async function forwarding_rule_request(access_token: string, corporation_id: number, path: string, method: string, body?: CorporationForwardingRuleUpdate | CorporationForwardingPauseUpdate) {
    const endpoint = `${API_ENDPOINT}/corporations/${corporation_id}/discord/forwarding-rules${path}`
    const response = await api_response(endpoint, { method, token: access_token, body, allow: [400, 403, 404] })
    if (!response.ok) {
        const detail = await response.json().then((json) => json.detail).catch(() => null)
        throw new FleetFollowError(detail ?? `HTTP ${response.status}`)
    }
    return await response.json() as CorporationForwardingRules
}

/** Settings > Fleet pings: the channels that get the fleet schedule and start pings. */
export async function get_corporation_forwarding_rules(access_token: string, corporation_id: number) {
    return await forwarding_rule_request(access_token, corporation_id, '', 'GET')
}

export async function save_corporation_forwarding_rule(access_token: string, corporation_id: number, event: string, body: CorporationForwardingRuleUpdate) {
    return await forwarding_rule_request(access_token, corporation_id, `/${event}`, 'PUT', body)
}

export async function remove_corporation_forwarding_rule(access_token: string, corporation_id: number, event: string) {
    return await forwarding_rule_request(access_token, corporation_id, `/${event}`, 'DELETE')
}

/** Stop posting while someone who shouldn't can see a channel. */
export async function save_corporation_channel_pause(access_token: string, corporation_id: number, body: CorporationForwardingPauseUpdate) {
    return await forwarding_rule_request(access_token, corporation_id, '', 'PUT', body)
}
