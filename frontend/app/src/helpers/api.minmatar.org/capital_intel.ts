import type { CapitalCheck, CapitalPilotList, CapitalTargets } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

// Capital pilot intel. Every endpoint answers 403 without the intel.capitals feature.
const API_ENDPOINT = `${import.meta.env.API_URL}/api/intel/capitals`

export async function get_capital_targets(access_token: string) {
    return await api_request<CapitalTargets>(`${API_ENDPOINT}/targets`, {
        token: access_token,
        error: 'Error fetching capital intel',
    })
}

export async function get_capital_pilots(access_token: string, alliance_id: number) {
    return await api_request<CapitalPilotList>(`${API_ENDPOINT}/targets/${alliance_id}/pilots`, {
        token: access_token,
        error: 'Error fetching capital pilots',
    })
}

// Mutations leave out the `error` label so a form shows the backend's own reason.
export async function add_capital_target(access_token: string, body: { name?: string, bloc_id?: number, alliance_id?: number }) {
    return await api_request<{ added: string[] }>(`${API_ENDPOINT}/targets`, {
        method: 'POST',
        token: access_token,
        body,
    })
}

export async function remove_capital_target(access_token: string, alliance_id: number) {
    return await api_request<null>(`${API_ENDPOINT}/targets/${alliance_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

export async function check_capital_local(access_token: string, text: string) {
    return await api_request<CapitalCheck>(`${API_ENDPOINT}/check`, {
        method: 'POST',
        token: access_token,
        body: { text },
    })
}
