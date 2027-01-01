import type {
    ManageAssistantAction, ManageChange, ManageChanges, ManageDiscordServer, ManageDiscordServerRow, ManageEntityMatch, ManageRequest, ManageRequestApproval, ManageRequestRow,
    ManageSettingFound, ManageSummary,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/manage`

/** The kinds the entity search (and EntityPicker) knows. */
export const MANAGE_ENTITY_KINDS = [
    'system',
    'corporation',
    'alliance',
    'type',
    'ship',
    'location',
    'character',
    'discord_channel',
] as const

export type ManageEntityKind = typeof MANAGE_ENTITY_KINDS[number]

export function is_manage_entity_kind(kind:string | null | undefined): kind is ManageEntityKind {
    return MANAGE_ENTITY_KINDS.includes(kind as ManageEntityKind)
}

/** The manage screens the user can reach and the queues waiting on them. */
export async function get_manage_summary(access_token:string) {
    return await api_request<ManageSummary>(`${API_ENDPOINT}/summary`, {
        token: access_token,
        error: 'Error fetching the manage summary',
    })
}

/** Name search for an entity picker: id (a string), name, detail, icon_url. */
export async function search_manage_entities(access_token:string, kind:ManageEntityKind, query:string) {
    const params = new URLSearchParams({ kind, q: query })
    return await api_request<ManageEntityMatch[]>(`${API_ENDPOINT}/search?${params}`, {
        token: access_token,
        error: 'Error searching',
    }) ?? []
}

/** What was changed on the settings screens the user can open, newest first; `before` is the last page's `next_before`. */
export async function get_manage_changes(access_token:string, before?:number) {
    return await api_request<ManageChanges>(`${API_ENDPOINT}/changes${before ? `?before=${before}` : ''}`, {
        token: access_token,
        error: 'Error fetching the changes',
    })
}

/** Puts back what a change changed. Throws with cause 409 and the reason when it can't be. */
export async function undo_manage_change(access_token:string, change_id:number) {
    return await api_request<ManageChange>(`${API_ENDPOINT}/changes/${change_id}/undo`, {
        method: 'POST',
        token: access_token,
    })
}

/** The Discord servers our bot is in, and where it can do more than it needs. Superusers only. */
export async function get_manage_discord_servers(access_token:string) {
    return await api_request<ManageDiscordServerRow[]>(`${API_ENDPOINT}/discord-servers`, {
        token: access_token,
        error: 'Error fetching the Discord servers',
    })
}

/** One of them, read from Discord now. */
export async function get_manage_discord_server(access_token:string, guild_id:string) {
    return await api_request<ManageDiscordServer>(`${API_ENDPOINT}/discord-servers/${guild_id}`, {
        token: access_token,
        error: 'Error fetching the Discord server',
    })
}

/** Settings by name, with their value now, on the screens the user can open. */
export async function find_manage_settings(access_token:string, query:string) {
    return await api_request<ManageSettingFound[]>(`${API_ENDPOINT}/settings?${new URLSearchParams({ q: query })}`, {
        token: access_token,
        error: 'Error searching the settings',
    }) ?? []
}

/** What waits for the user to approve, oldest first. */
export async function get_manage_requests(access_token:string) {
    return await api_request<ManageRequestRow[]>(`${API_ENDPOINT}/requests`, {
        token: access_token,
        error: 'Error fetching what waits for approval',
    }) ?? []
}

/** One request with each value now and asked for. Cause 404 when it isn't the user's to see. */
export async function get_manage_request(access_token:string, request_id:number) {
    return await api_request<ManageRequest>(`${API_ENDPOINT}/requests/${request_id}`, {
        token: access_token,
        error: 'Error fetching the request',
    })
}

/** Approves the ticked changes, all or none. Throws with cause 409 and the reason when it can't be. */
export async function approve_manage_request(access_token:string, request_id:number, changes:ManageRequestApproval['changes']) {
    return await api_request<ManageRequest>(`${API_ENDPOINT}/requests/${request_id}/approve`, {
        method: 'POST',
        token: access_token,
        body: { changes },
    })
}

/** Turns a request down, or takes back one's own. Throws with cause 409 when it was answered already. */
export async function close_manage_request(access_token:string, request_id:number, answer:'turn-down' | 'withdraw') {
    return await api_request<ManageRequest>(`${API_ENDPOINT}/requests/${request_id}/${answer}`, {
        method: 'POST',
        token: access_token,
    })
}

/** What assistants can change and what needs approval; superusers only. */
export async function get_assistant_actions(access_token:string) {
    return await api_request<ManageAssistantAction[]>(`${API_ENDPOINT}/assistants`, {
        token: access_token,
        error: 'Error fetching the assistants\' actions',
    }) ?? []
}

/** Whether an action needs approval from now on; answers with every action. */
export async function set_assistant_action(access_token:string, action:string, needs_approval:boolean) {
    return await api_request<ManageAssistantAction[]>(`${API_ENDPOINT}/assistants/${encodeURIComponent(action)}`, {
        method: 'PATCH',
        token: access_token,
        body: { needs_approval },
    }) ?? []
}
