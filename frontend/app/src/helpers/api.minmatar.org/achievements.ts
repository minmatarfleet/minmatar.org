import { api_request } from '@helpers/api.minmatar.org/client'
import type { PilotAchievements, PilotDeploymentDetail } from '@dtypes/api.minmatar.org'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/achievements`

export async function get_my_achievements(access_token:string) {
    return await api_request<PilotAchievements>(`${API_ENDPOINT}/me`, {
        token: access_token,
        error: 'Error fetching your achievements',
    })
}

/** By the pilot's main: an alt answers 404. */
export async function get_pilot_achievements(access_token:string, character_id:number) {
    return await api_request<PilotAchievements>(`${API_ENDPOINT}/pilots/${character_id}`, {
        token: access_token,
        error: 'Error fetching this pilot\'s achievements',
    })
}

export async function get_pilot_deployment(access_token:string, character_id:number, deployment:string) {
    return await api_request<PilotDeploymentDetail>(`${API_ENDPOINT}/pilots/${character_id}/deployments/${encodeURIComponent(deployment)}`, {
        token: access_token,
        error: 'Error fetching this deployment',
    })
}
