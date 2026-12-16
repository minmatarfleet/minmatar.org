import type {
    BattleReport,
    BattleReportCreate,
    BattleReportListItem,
    BattleReportPatch,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/brs`

/** Recent reports the viewer may open, or the viewer's own (building ones too). */
export async function get_battle_reports(access_token: string | null, mine: boolean = false): Promise<BattleReportListItem[]> {
    return await api_request<BattleReportListItem[]>(`${API_ENDPOINT}${mine ? '?mine=true' : ''}`, {
        token: access_token ?? undefined,
        error: 'Error fetching battle reports',
    }) ?? []
}

/** One report; null when it doesn't exist. Throws with cause 403 for a members-only report. */
export async function get_battle_report(access_token: string | null, slug: string): Promise<BattleReport | null> {
    return await api_request<BattleReport | null>(`${API_ENDPOINT}/${encodeURIComponent(slug)}`, {
        token: access_token ?? undefined,
        allow: [404],
    })
}

export async function create_battle_report(access_token: string, body: BattleReportCreate): Promise<BattleReportListItem> {
    return await api_request<BattleReportListItem>(API_ENDPOINT, {
        method: 'POST',
        token: access_token,
        body,
    })
}

export async function patch_battle_report(access_token: string, slug: string, body: BattleReportPatch): Promise<BattleReport> {
    return await api_request<BattleReport>(`${API_ENDPOINT}/${encodeURIComponent(slug)}`, {
        method: 'PATCH',
        token: access_token,
        body,
    })
}

export async function rebuild_battle_report(access_token: string, slug: string): Promise<BattleReport> {
    return await api_request<BattleReport>(`${API_ENDPOINT}/${encodeURIComponent(slug)}/rebuild`, {
        method: 'POST',
        token: access_token,
    })
}

export async function delete_battle_report(access_token: string, slug: string): Promise<void> {
    await api_request<null>(`${API_ENDPOINT}/${encodeURIComponent(slug)}`, {
        method: 'DELETE',
        token: access_token,
    })
}
