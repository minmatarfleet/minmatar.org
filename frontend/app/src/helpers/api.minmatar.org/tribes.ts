import type {
    TribeGroupExternalGuild,
    TribeGroupExternalGuildIn,
    TribeGroupExternalGuildOptions,
    GroupCorporationFollow,
    GroupCorporationFollowDecision,
    TribeGroupMemberRank,
    TribeGroupRankIn,
    TribeGroupRankPatch,
    MiningGoals,
    MiningMonth,
    TribeGroupRanks,
    TribeGroupRequirementIn,
    TribeGroupRequirements,
    TribeAbout,
    TribeGroupAbout,
    Tribe,
    TribeGroup,
    TribeMembership,
    MembershipQueue,
    MembershipReview,
    MembershipAuditEvent,
    ApproveMembership,
    DenyMembership,
    TribeAvailableCharacter,
    TribeGroupRosterEntry,
    TribeGroupShowcase,
    CharacterMembership,
    TribeExternalGuildJoin,
    TribeExternalGuildJoinError,
    TribeGroupPublishing,
    TribeGroupPublishingPatch,
    PublishableGroup,
    PublishingKind,
    DiscordChannel,
    DiscordChannelKind,
    TribeEvent,
    TribeEventCreate,
    TribeEventPatch,
    TribeEventAnnouncementPreview,
    TribeInvitation,
    TribeInvitationBlocked,
    TribeInvitationCandidate,
    TribeInvitationsError,
    TribeChiefCandidate,
    TribeChiefSeat,
    TribeChiefVolunteer,
    TribeDiscordSettings,
    TribeDiscordMappingUpdate,
    TribeCreate,
    TribeGroupCreate,
    TribeStructurePatch,
    TribeGroupConfig,
    TribeGroupRules,
    TribeGroupRulesPatch,
    TribeGroupGrant,
    TribeConfigLog,
    TribeSettingsPatch,
    TribeGroupAboutPatch,
    TribeChiefStepDown,
    TribeChiefTarget,
} from '@dtypes/api.minmatar.org'
import { query_string } from '@helpers/string'
import { discord_bot_pick_query, type DiscordBotPick } from '@helpers/discord_bot'
import { api_request, api_response, read_json, response_error_message } from '@helpers/api.minmatar.org/client'

/** A group's secondary Discord server binding (#3001); null when refused. */
export async function get_group_external_guild(access_token:string, group_id:number) {
    return await api_request<TribeGroupExternalGuild>(`${API_ENDPOINT}/groups/${group_id}/external-guild`, {
        token: access_token,
        allow: [403, 404],
    })
}

/** A server's roles and text channels, to bind the group (People Team); null on failure. */
export async function get_group_external_guild_options(access_token:string, group_id:number, guild_id:string) {
    const body = await api_request<TribeGroupExternalGuildOptions>(
        `${API_ENDPOINT}/groups/${group_id}/external-guild/options?guild_id=${encodeURIComponent(guild_id)}`,
        { token: access_token, allow: [403, 404, 502] },
    )
    // A refusal's body is {detail}: the pickers show their "couldn't read" line.
    return body && Array.isArray(body.roles) ? body : null
}

/** Bind the group to a server, or change the binding. Returns it, or the API's reason. */
export async function save_group_external_guild(
    access_token:string,
    group_id:number,
    body:TribeGroupExternalGuildIn,
): Promise<{ data: TribeGroupExternalGuild | null, error: string | null }> {
    const response = await api_response(`${API_ENDPOINT}/groups/${group_id}/external-guild`, {
        method: 'PUT',
        token: access_token,
        body,
        allow: [400, 403, 404, 502],
    })
    if (response.ok)
        return { data: await response.json() as TribeGroupExternalGuild, error: null }
    return { data: null, error: await response_error_message(response) }
}

/** A group's ranks, their Discord roles and holders (chiefs, #3001); null when refused. */
export async function get_group_ranks(access_token:string, group_id:number) {
    return await api_request<TribeGroupRanks>(`${API_ENDPOINT}/groups/${group_id}/ranks`, {
        token: access_token,
        allow: [403, 404],
    })
}

/**
 * Add a rank (rank_id null, body RankIn), change one (body RankPatch), or
 * remove one (body null). Returns the group's ranks, or the API's reason.
 */
export async function save_group_rank(
    access_token:string,
    group_id:number,
    rank_id:number | null,
    body:TribeGroupRankIn | TribeGroupRankPatch | null,
): Promise<{ data: TribeGroupRanks | null, error: string | null }> {
    const url = `${API_ENDPOINT}/groups/${group_id}/ranks${rank_id ? `/${rank_id}` : ''}`
    const method = body === null ? 'DELETE' : rank_id ? 'PATCH' : 'POST'
    const response = await api_response(url, {
        method,
        token: access_token,
        ...(body === null ? {} : { body }),
        allow: [400, 403, 404, 502],
    })
    if (response.ok)
        return { data: await response.json() as TribeGroupRanks, error: null }
    return { data: null, error: await response_error_message(response) }
}

/**
 * Give a member one of the group's ranks, or none (rank_id null, #3317).
 * Returns the member's rank, or the API's reason.
 */
export async function set_member_rank(
    access_token:string,
    group_id:number,
    membership_id:number,
    rank_id:number | null,
): Promise<{ data: TribeGroupMemberRank | null, error: string | null }> {
    const response = await api_response(`${API_ENDPOINT}/groups/${group_id}/memberships/${membership_id}/rank`, {
        method: 'PATCH',
        token: access_token,
        body: { rank_id },
        allow: [400, 403, 404, 502],
    })
    if (response.ok)
        return { data: await response.json() as TribeGroupMemberRank, error: null }
    return { data: null, error: await response_error_message(response) }
}

const API_ENDPOINT = `${import.meta.env.API_URL}/api/tribes`

export async function get_tribes(): Promise<Tribe[]> {
    return await api_request<Tribe[]>(API_ENDPOINT, {
        error: 'Error fetching tribes',
    })
}

/** Archived tribes, for pilots with the tribes.structure.manage gate. */
export async function get_archived_tribes(access_token:string): Promise<Tribe[]> {
    return await api_request<Tribe[]>(`${API_ENDPOINT}/?archived=true`, {
        token: access_token,
        error: 'Error fetching archived tribes',
    })
}

/** Archived groups of a tribe, for structure managers. */
export async function get_archived_tribe_groups(access_token:string, tribe_id:number): Promise<TribeGroup[]> {
    return await api_request<TribeGroup[]>(`${API_ENDPOINT}/${tribe_id}/groups?archived=true`, {
        token: access_token,
        error: 'Error fetching archived groups',
    })
}

/** A refused structure change; the message is the API's, safe to show. */
export class TribeStructureError extends Error {}

async function structure_write<T>(access_token:string, endpoint:string, method:string, body:object): Promise<T> {
    const response = await api_response(endpoint, {
        method,
        token: access_token,
        body,
        allow: [400, 403, 404, 409, 502],
    })
    if (!response.ok) {
        const payload = await response.json().catch(() => ({}))
        throw new TribeStructureError(payload.detail ?? `Error ${response.status}`)
    }
    return await response.json() as T
}

export async function create_tribe(access_token:string, body:TribeCreate) {
    return await structure_write<Tribe>(access_token, `${API_ENDPOINT}/`, 'POST', body)
}

export async function update_tribe(access_token:string, tribe_id:number, body:TribeStructurePatch) {
    return await structure_write<Tribe>(access_token, `${API_ENDPOINT}/${tribe_id}`, 'PATCH', body)
}

export async function create_tribe_group(access_token:string, tribe_id:number, body:TribeGroupCreate) {
    return await structure_write<TribeGroup>(access_token, `${API_ENDPOINT}/${tribe_id}/groups`, 'POST', body)
}

export async function update_tribe_group(access_token:string, tribe_id:number, group_id:number, body:TribeStructurePatch) {
    return await structure_write<TribeGroup>(access_token, `${API_ENDPOINT}/${tribe_id}/groups/${group_id}`, 'PATCH', body)
}

export class TribeDiscordError extends Error {}

async function tribe_discord_write<T>(
    access_token: string,
    endpoint: string,
    method: string,
    body?: TribeDiscordMappingUpdate,
): Promise<T> {
    const response = await api_response(endpoint, {
        method,
        token: access_token,
        body,
        allow: [400, 403, 404],
    })
    if (response.status === 400) {
        const payload = await response.json().catch(() => ({}))
        throw new TribeDiscordError(payload.detail ?? 'invalid')
    }
    if (!response.ok)
        return null as T
    return await response.json() as T
}

/** The tribe's Discord server, or null when the viewer is not the chief. */
export async function get_tribe_discord(access_token: string, tribe_id: number) {
    return await tribe_discord_write<TribeDiscordSettings | null>(
        access_token, `${API_ENDPOINT}/${tribe_id}/discord`, 'GET',
    )
}

export async function save_tribe_discord_roles(
    access_token: string,
    tribe_id: number,
    mappings: TribeDiscordMappingUpdate['mappings'],
) {
    return await tribe_discord_write<TribeDiscordSettings>(
        access_token,
        `${API_ENDPOINT}/${tribe_id}/discord`,
        'PUT',
        { mappings },
    )
}

/** Queue a fresh read of the server's roles. The form keeps the roles it already has. */
export async function refresh_tribe_discord_roles(access_token: string, tribe_id: number) {
    return await tribe_discord_write<TribeDiscordSettings>(
        access_token, `${API_ENDPOINT}/${tribe_id}/discord/refresh`, 'POST',
    )
}

export async function disconnect_tribe_discord(access_token: string, tribe_id: number) {
    return await tribe_discord_write<TribeDiscordSettings | null>(
        access_token, `${API_ENDPOINT}/${tribe_id}/discord`, 'DELETE',
    )
}

/** Browser URL that starts adding the bot, then returns to the tribe page. */
export function tribe_discord_bot_connect_url(api_url: string, tribe_id: number, code: string, pick: DiscordBotPick = {}) {
    return `${api_url}/api/tribes/${tribe_id}/discord/bot/connect?code=${encodeURIComponent(code)}${discord_bot_pick_query(pick)}`
}

/** The same for a group's second server; returns to the group's settings. */
export function tribe_group_discord_bot_connect_url(api_url: string, group_id: number, code: string, pick: DiscordBotPick = {}) {
    return `${api_url}/api/tribes/groups/${group_id}/external-guild/bot/connect?code=${encodeURIComponent(code)}${discord_bot_pick_query(pick)}`
}

export async function get_tribe(id: number, access_token?: string | false | null): Promise<Tribe> {
    return await api_request<Tribe>(`${API_ENDPOINT}/${id}`, {
        token: access_token,
        error: 'Error fetching tribe',
    })
}

export async function get_tribe_about(
    tribe_id: number,
    access_token?: string | false | null,
): Promise<TribeAbout> {
    return await api_request<TribeAbout>(`${API_ENDPOINT}/${tribe_id}/about`, {
        token: access_token,
        error: 'Error fetching tribe about',
    })
}

export async function get_tribe_group_about(
    tribe_id: number,
    group_id: number,
    access_token?: string | false | null,
): Promise<TribeGroupAbout> {
    return await api_request<TribeGroupAbout>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/about`, {
        token: access_token,
        error: 'Error fetching tribe group about',
    })
}

export async function get_tribe_groups(
    tribe_id: number,
    access_token?: string | false | null,
): Promise<TribeGroup[]> {
    return await api_request<TribeGroup[]>(`${API_ENDPOINT}/${tribe_id}/groups`, {
        token: access_token,
        error: 'Error fetching tribe groups',
    })
}

export async function get_tribe_group(
    tribe_id: number,
    group_id: number,
    access_token?: string | false | null,
): Promise<TribeGroup> {
    return await api_request<TribeGroup>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}`, {
        token: access_token,
        error: 'Error fetching tribe groups',
    })
}

export type GetMembershipsOptions = {
    status?: string
    /** Only the caller's membership (for tribe landing tiles). */
    mine?: boolean
    /** Live asset/skill checks per committed character (members management page). */
    include_requirements?: boolean
}

export async function get_memberships(
    access_token: string,
    tribe_id: number,
    group_id: number,
    statusOrOptions?: string | GetMembershipsOptions,
): Promise<TribeMembership[]> {
    const options: GetMembershipsOptions =
        typeof statusOrOptions === 'string'
            ? { status: statusOrOptions }
            : (statusOrOptions ?? {})

    const params = new URLSearchParams()
    if (options.status) params.set('status', options.status)
    if (options.mine) params.set('mine', 'true')
    if (options.include_requirements) params.set('include_requirements', 'true')

    const query = params.toString()

    return await api_request<TribeMembership[]>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/memberships${query ? `?${query}` : ''}`, {
        token: access_token,
        error: 'Error fetching memberships',
    })
}

export async function get_membership_characters_available(
    access_token: string,
    tribe_id: number,
    group_id: number,
): Promise<TribeAvailableCharacter[]> {
    return await api_request<TribeAvailableCharacter[]>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/memberships/characters-available`, {
        token: access_token,
        error: 'Error fetching available characters',
    })
}

export async function apply_to_group(
    access_token: string,
    tribe_id: number,
    group_id: number,
    character_ids: number[] = [],
): Promise<TribeMembership> {
    return await api_request<TribeMembership>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/memberships`, {
        method: 'POST',
        token: access_token,
        body: { character_ids },
        error: 'Error applying to group',
    })
}

export async function leave_group(
    access_token: string,
    tribe_id: number,
    group_id: number,
    membership_id: number,
): Promise<void> {
    await api_response(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/memberships/${membership_id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error leaving group',
    })
}

export async function delete_membership(
    access_token: string,
    tribe_id: number,
    group_id: number,
    membership_id: number,
    inactive: boolean = false,
): Promise<void> {
    await api_response(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/memberships/${membership_id}${inactive ? '?inactive=true' : ''}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error deleting membership',
    })
}

export async function delete_membership_character(
    access_token: string,
    tribe_id: number,
    group_id: number,
    membership_id: number,
    character_id: number,
): Promise<void> {
    await api_response(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/memberships/${membership_id}/characters/${character_id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error deleting membership character',
    })
}

export async function approve_membership(
    access_token: string,
    tribe_id: number,
    group_id: number,
    membership_id: number,
    body?: ApproveMembership,
): Promise<TribeMembership> {
    return await api_request<TribeMembership>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/memberships/${membership_id}/approve`, {
        method: 'POST',
        token: access_token,
        body: body,
        error: 'Error approving membership',
    })
}

/** Decline with a reason, a message to the pilot and a wait before they may apply again. */
export async function deny_membership(
    access_token: string,
    tribe_id: number,
    group_id: number,
    membership_id: number,
    body?: DenyMembership,
): Promise<TribeMembership> {
    return await api_request<TribeMembership>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/memberships/${membership_id}/deny`, {
        method: 'POST',
        token: access_token,
        body: body,
        error: 'Error denying membership',
    })
}

export type MembershipQueueView = 'requests' | 'members' | 'inactive'

/** The chief's queue: requests oldest first, members longest-serving first, former members. */
export async function get_membership_queue(access_token: string, tribe_id: number, group_id: number, view: MembershipQueueView) {
    return await api_request<MembershipQueue>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/membership-queue?view=${view}`, {
        token: access_token,
        error: 'Error fetching the membership queue',
    })
}

/** Why a pilot qualifies: hulls and where they are, skills, activity, trial and history. */
export async function get_membership_review(access_token: string, tribe_id: number, group_id: number, membership_id: number) {
    return await api_request<MembershipReview>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/memberships/${membership_id}/review`, {
        token: access_token,
        error: 'Error fetching the membership review',
    })
}

/** Every application, approval, decline and removal in the group, newest first. */
export async function get_membership_audit(access_token: string, tribe_id: number, group_id: number) {
    return await api_request<MembershipAuditEvent[]>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/membership-audit`, {
        token: access_token,
        error: 'Error fetching the audit log',
    })
}

export async function get_tribe_group_roster(
    access_token: string,
    tribe_id: number,
    group_id: number,
): Promise<TribeGroupRosterEntry[]> {
    return await api_request<TribeGroupRosterEntry[]>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/roster`, {
        token: access_token,
        error: 'Error fetching tribe group roster',
    })
}

export async function get_tribe_group_showcase(
    tribe_id: number,
    group_id: number,
    access_token?: string | false | null,
): Promise<TribeGroupShowcase> {
    return await api_request<TribeGroupShowcase>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/showcase`, {
        token: access_token,
        error: 'Error fetching tribe group showcase',
    })
}

export async function add_character_to_membership(
    access_token: string,
    tribe_id: number,
    group_id: number,
    membership_id: number,
    character_id: number,
): Promise<CharacterMembership> {
    return await api_request<CharacterMembership>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/memberships/${membership_id}/characters`, {
        method: 'POST',
        token: access_token,
        body: { character_id: character_id },
        error: 'Error applying to group',
    })
}

/**
 * Starts a join of the group's own Discord server. A refusal the backend
 * explains (400/404) comes back as `{ ok: false }` with its `code` and the
 * group page to show it on; other failures throw.
 */
export async function get_external_guild_join(
    access_token: string,
    group_id: number,
    redirect_url: string | null,
): Promise<
    | { ok: true, join: TribeExternalGuildJoin }
    | { ok: false, error: TribeExternalGuildJoinError }
> {
    const query = query_string({
        group_id,
        ...(redirect_url && { redirect_url }),
    })

    const response = await api_response(`${API_ENDPOINT}/external-guild/join?${query}`, {
        token: access_token,
        error: 'Error starting external guild join',
        allow: [400, 404],
    })

    if (response.ok)
        return { ok: true, join: await read_json<TribeExternalGuildJoin>(response) }

    return { ok: false, error: await read_json<TribeExternalGuildJoinError>(response) }
}

// Tribe publishing (docs/tribes/tribe-publishing.md)

/** Who may publish as the group and its Discord channel (group managers only). */
export async function get_group_publishing(access_token:string, group_id:number) {
    return await api_request<TribeGroupPublishing>(`${API_ENDPOINT}/groups/${group_id}/publishing`, {
        token: access_token,
        error: 'Error fetching group publishing settings',
    })
}

/** Every field optional; left out means unchanged. `discord_channel_id: null` falls back to the tribe's channel. */
export async function update_group_publishing(access_token:string, group_id:number, patch:TribeGroupPublishingPatch) {
    return await api_request<TribeGroupPublishing>(`${API_ENDPOINT}/groups/${group_id}/publishing`, {
        method: 'PATCH',
        token: access_token,
        body: patch,
        error: 'Error updating group publishing settings',
    })
}

/** A group's requirements and the staging locations a ship can name (chiefs, #3001); null when refused. */
export async function get_group_requirements(access_token:string, group_id:number) {
    return await api_request<TribeGroupRequirements>(`${API_ENDPOINT}/groups/${group_id}/requirements`, {
        token: access_token,
        allow: [403, 404],
    })
}

/**
 * Add a requirement (requirement_id null), replace one, or remove one
 * (body null). Returns the group's requirements, or the API's reason for a
 * refused change.
 */
export async function save_group_requirement(
    access_token:string,
    group_id:number,
    requirement_id:number | null,
    body:TribeGroupRequirementIn | null,
): Promise<{ data: TribeGroupRequirements | null, error: string | null }> {
    const url = `${API_ENDPOINT}/groups/${group_id}/requirements${requirement_id ? `/${requirement_id}` : ''}`
    const method = body === null ? 'DELETE' : requirement_id ? 'PUT' : 'POST'
    const response = await api_response(url, {
        method,
        token: access_token,
        ...(body === null ? {} : { body }),
        allow: [400, 403, 404, 502],
    })
    if (response.ok)
        return { data: await response.json() as TribeGroupRequirements, error: null }
    return { data: null, error: await response_error_message(response) }
}

/** Groups the viewer may post, schedule fleets or create events as. */
export async function get_publishable_groups(access_token:string, kind:PublishingKind) {
    return await api_request<PublishableGroup[]>(`${API_ENDPOINT}/publishable-groups?kind=${kind}`, {
        token: access_token,
        error: 'Error fetching publishable groups',
    })
}

/** The guild's text channels, or voice channels (stage included). Ids are strings. */
export async function get_discord_channels(access_token:string, kind:DiscordChannelKind = 'text') {
    return await api_request<DiscordChannel[]>(`${API_ENDPOINT}/discord-channels?kind=${kind}`, {
        token: access_token,
        error: 'Error fetching Discord channels',
    })
}

/** Upcoming events plus ones cancelled in the last 24 hours; members-only ones need a token. */
export async function get_group_events(group_id:number, access_token?:string | false | null) {
    return await api_request<TribeEvent[]>(`${API_ENDPOINT}/groups/${group_id}/events`, {
        token: access_token,
        error: 'Error fetching group events',
    })
}

export async function create_group_event(access_token:string, group_id:number, event:TribeEventCreate) {
    return await api_request<TribeEvent>(`${API_ENDPOINT}/groups/${group_id}/events`, {
        method: 'POST',
        token: access_token,
        body: event,
        error: 'Error creating event',
    })
}

/** The announcement a new event would post (same builder as the real one). */
export async function preview_event_announcement(access_token:string, group_id:number, event:TribeEventCreate) {
    return await api_request<TribeEventAnnouncementPreview>(`${API_ENDPOINT}/groups/${group_id}/events/announcement-preview`, {
        method: 'POST',
        token: access_token,
        body: event,
        error: 'Error previewing event announcement',
    })
}

export async function update_tribe_event(access_token:string, event_id:number, patch:TribeEventPatch) {
    return await api_request<TribeEvent>(`${API_ENDPOINT}/events/${event_id}`, {
        method: 'PATCH',
        token: access_token,
        body: patch,
        error: 'Error updating event',
    })
}

export async function cancel_tribe_event(access_token:string, event_id:number) {
    return await api_request<TribeEvent>(`${API_ENDPOINT}/events/${event_id}/cancel`, {
        method: 'POST',
        token: access_token,
        error: 'Error cancelling event',
    })
}

export async function get_group_invitations(access_token:string, tribe_id:number, group_id:number) {
    return await api_request<TribeInvitation[]>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/invitations`, {
        token: access_token,
        error: 'Error fetching invitations',
    })
}

/** Invites every pilot, or nobody: `blocked` then names the ones who can't be invited. */
export async function send_group_invitations(access_token:string, tribe_id:number, group_id:number, user_ids:number[], note:string = ''): Promise<{ invitations: TribeInvitation[], blocked: TribeInvitationBlocked[] }> {
    const response = await api_response(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/invitations`, {
        method: 'POST',
        token: access_token,
        body: { user_ids, note },
        allow: [400],
        error: 'Error sending invitations',
    })
    if (response.ok)
        return { invitations: await read_json<TribeInvitation[]>(response), blocked: [] }
    const refused = await read_json<TribeInvitationsError>(response)
    if (!refused?.blocked?.length)
        throw new Error(refused?.detail ?? '', { cause: response.status })
    return { invitations: [], blocked: refused.blocked }
}

export async function withdraw_group_invitation(access_token:string, tribe_id:number, group_id:number, invitation_id:number) {
    return await api_request<TribeInvitation>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/invitations/${invitation_id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error withdrawing invitation',
    })
}

export async function get_invitation_candidates(access_token:string, tribe_id:number, group_id:number, q:string) {
    return await api_request<TribeInvitationCandidate[]>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/invitations/candidates?${query_string({ q })}`, {
        token: access_token,
        error: 'Error searching pilots',
    })
}

export async function get_my_invitations(access_token:string) {
    return await api_request<TribeInvitation[]>(`${API_ENDPOINT}/invitations/mine`, {
        token: access_token,
        error: 'Error fetching your invitations',
    })
}

export async function accept_invitation(access_token:string, invitation_id:number, character_ids:number[]) {
    return await api_request<TribeMembership>(`${API_ENDPOINT}/invitations/${invitation_id}/accept`, {
        method: 'POST',
        token: access_token,
        body: { character_ids },
        error: 'Error joining the group',
    })
}

export async function decline_invitation(access_token:string, invitation_id:number) {
    return await api_request<TribeInvitation>(`${API_ENDPOINT}/invitations/${invitation_id}/decline`, {
        method: 'POST',
        token: access_token,
        error: 'Error declining the invitation',
    })
}

// Chief volunteers: offer to lead the tribe (group_id null) or a group that
// wants more chiefs.
export async function volunteer_for_chief(access_token:string, tribe_id:number, group_id:number | null, note:string = '') {
    return await api_request<TribeChiefVolunteer>(`${API_ENDPOINT}/${tribe_id}/chief-volunteers`, {
        method: 'POST',
        token: access_token,
        body: { tribe_group_id: group_id, note },
        error: 'Error sending your offer',
    })
}

export async function get_chief_volunteers(access_token:string, tribe_id:number, group_id:number | null) {
    const query = group_id ? `?${query_string({ tribe_group_id: group_id })}` : ''
    return await api_request<TribeChiefVolunteer[]>(`${API_ENDPOINT}/${tribe_id}/chief-volunteers${query}`, {
        token: access_token,
        error: 'Error fetching volunteers',
    })
}

export async function answer_chief_volunteer(access_token:string, volunteer_id:number, action:'appoint' | 'decline') {
    return await api_request<TribeChiefVolunteer>(`${API_ENDPOINT}/chief-volunteers/${volunteer_id}/${action}`, {
        method: 'POST',
        token: access_token,
        error: action === 'appoint' ? 'Error appointing the chief' : 'Error answering the volunteer',
    })
}

// The volunteer takes back their own waiting offer.
export async function withdraw_chief_volunteer(access_token:string, volunteer_id:number) {
    return await api_request<TribeChiefVolunteer>(`${API_ENDPOINT}/chief-volunteers/${volunteer_id}/withdraw`, {
        method: 'POST',
        token: access_token,
        error: 'Error withdrawing your offer',
    })
}

// Find a pilot to make chief. With members_of, only that group's active
// members are found, and the group's tribe chief may search too.
export async function get_chief_candidates(access_token:string, q:string, members_of:number | null = null, tribe_members_of:number | null = null) {
    const params = members_of ? { q, tribe_group_id: members_of } : tribe_members_of ? { q, tribe_id: tribe_members_of } : { q }
    return await api_request<TribeChiefCandidate[]>(`${API_ENDPOINT}/chief-candidates?${query_string(params)}`, {
        token: access_token,
        error: 'Error searching pilots',
    })
}

/**
 * Set or clear a tribe's chief (group_id null), or change a group's chiefs:
 * user_id alone adds one, with replaces_user_id it swaps them, and
 * replaces_user_id alone removes that chief.
 */
export async function set_chief(access_token:string, tribe_id:number, group_id:number | null, user_id:number | null, replaces_user_id:number | null = null) {
    const path = group_id ? `${tribe_id}/groups/${group_id}/chief` : `${tribe_id}/chief`
    return await api_request<TribeChiefSeat>(`${API_ENDPOINT}/${path}`, {
        method: 'PUT',
        token: access_token,
        body: { user_id, ...(replaces_user_id ? { replaces_user_id } : {}) },
        error: 'Error changing the chief',
    })
}

/** How many chiefs a group wants (its tribe chief, or structure managers). */
export async function set_chief_target(access_token:string, tribe_id:number, group_id:number, chief_target:number) {
    return await api_request<TribeChiefTarget>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/chief-target`, {
        method: 'PUT',
        token: access_token,
        body: { chief_target },
        error: 'Error saving how many chiefs the group wants',
    })
}

export class GroupFollowError extends Error {}

/** Corporations that asked for the group's fleet posts in their own Discord (managers only). */
export async function get_group_corporation_follows(access_token:string, group_id:number) {
    return await api_request<GroupCorporationFollow[]>(`${API_ENDPOINT}/groups/${group_id}/corporation-follows`, {
        token: access_token,
        error: 'Error loading corporation follows',
    })
}

/** Approve or revoke a corporation's follow; returns the group's follows. */
export async function decide_group_corporation_follow(
    access_token:string,
    group_id:number,
    follow_id:number,
    payload:GroupCorporationFollowDecision,
) {
    const response = await api_response(`${API_ENDPOINT}/groups/${group_id}/corporation-follows/${follow_id}`, {
        method: 'POST',
        token: access_token,
        body: payload,
        allow: [403, 404],
    })
    if (!response.ok) {
        const body = await response.json().catch(() => ({}))
        throw new GroupFollowError(body.detail ?? `HTTP ${response.status}`)
    }
    return await response.json() as GroupCorporationFollow[]
}

// Superuser configuration (tribes.configure) and chief tools. Refusals throw
// TribeStructureError with the API's message.

/** A group's join rules, switches and granted features (superusers); null when refused. */
export async function get_group_config(access_token:string, group_id:number) {
    return await api_request<TribeGroupConfig>(`${API_ENDPOINT}/groups/${group_id}/config`, {
        token: access_token,
        allow: [403, 404],
    })
}

export async function update_group_rules(access_token:string, group_id:number, patch:TribeGroupRulesPatch) {
    return await structure_write<TribeGroupRules>(access_token, `${API_ENDPOINT}/groups/${group_id}/rules`, 'PATCH', patch)
}

/** Give a pilot feature to the group's members, or take it away; returns every grantable feature. */
export async function set_group_grant(access_token:string, group_id:number, code:string, granted:boolean) {
    return await structure_write<TribeGroupGrant[]>(access_token, `${API_ENDPOINT}/groups/${group_id}/grants`, 'PUT', { code, granted })
}

/** Lock or unlock a group's requirement or rank so chiefs can't change it. */
export async function set_group_lock(access_token:string, group_id:number, kind:'requirements' | 'ranks', item_id:number, locked:boolean) {
    return await structure_write<{ id: number, locked: boolean }>(
        access_token,
        `${API_ENDPOINT}/groups/${group_id}/${kind}/${item_id}/lock`,
        'PUT',
        { locked },
    )
}

/** The configuration log, newest first (superusers); null when refused. */
export async function get_config_log(access_token:string, filters:{ tribe_id?:number, group_id?:number, limit?:number, offset?:number } = {}) {
    return await api_request<TribeConfigLog>(`${API_ENDPOINT}/config-log?${query_string(Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== undefined)))}`, {
        token: access_token,
        allow: [403],
    })
}

export async function update_tribe_settings(access_token:string, tribe_id:number, patch:TribeSettingsPatch) {
    return await structure_write<object>(access_token, `${API_ENDPOINT}/${tribe_id}/settings`, 'PATCH', patch)
}

export async function update_group_about(access_token:string, group_id:number, patch:TribeGroupAboutPatch) {
    return await structure_write<{ group_id: number, description: string, content: string }>(
        access_token,
        `${API_ENDPOINT}/groups/${group_id}/about`,
        'PATCH',
        patch,
    )
}

/** Leave your chief seat; successor_user_id puts a member forward for the executor to appoint. */
export async function step_down_chief(access_token:string, tribe_id:number, group_id:number | null, successor_user_id:number | null) {
    const path = group_id ? `${tribe_id}/groups/${group_id}/chief/step-down` : `${tribe_id}/chief/step-down`
    return await structure_write<TribeChiefStepDown>(access_token, `${API_ENDPOINT}/${path}`, 'POST', {
        ...(successor_user_id ? { successor_user_id } : {}),
    })
}

/** The Mining group's month for its Activity tab; `month` is YYYY-MM, this month when left out. */
export async function get_mining_month(tribe_id:number, group_id:number, month:string | null, access_token?:string | false) {
    const query = month ? `?month=${encodeURIComponent(month)}` : ''
    return await api_request<MiningMonth>(`${API_ENDPOINT}/${tribe_id}/groups/${group_id}/mining-month${query}`, {
        ...(access_token ? { token: access_token } : {}),
        error: 'Error fetching the mining month',
    })
}

/** This and next month's Mining goal, for its chiefs. */
export async function get_mining_goals(access_token:string, group_id:number) {
    return await api_request<MiningGoals>(`${API_ENDPOINT}/groups/${group_id}/mining-goal`, {
        token: access_token,
    })
}

/** Confirm or change a month's goal. The API's reason when refused, else null. */
export async function put_mining_goal(access_token:string, group_id:number, month:string, m3:number): Promise<string | null> {
    const response = await api_response(`${API_ENDPOINT}/groups/${group_id}/mining-goal`, {
        method: 'PUT',
        token: access_token,
        body: { month, m3 },
        allow: [400, 403, 404],
    })
    if (response.ok) return null
    const body = await response.json().catch(() => null)
    return body?.detail ?? response.statusText
}
