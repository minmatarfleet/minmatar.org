import type { ManageChange, ManageChanges, ManageEntityMatch, ManageSettingFound, ManageSummary } from '@dtypes/api.minmatar.org'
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

/** Settings by name, with their value now, on the screens the user can open. */
export async function find_manage_settings(access_token:string, query:string) {
    return await api_request<ManageSettingFound[]>(`${API_ENDPOINT}/settings?${new URLSearchParams({ q: query })}`, {
        token: access_token,
        error: 'Error searching the settings',
    }) ?? []
}
