import type { AssociateActionBody, AssociateChecks, AssociateCorporation, AssociateRequest } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/applications/associates`

/** The corporations the pilot is CEO of and could bring in, each with its request. */
export async function get_led_corporations(access_token: string) {
    return await api_request<AssociateCorporation[]>(API_ENDPOINT, { token: access_token })
}

/** What the site can see of a corporation in EVE right now. */
export async function get_associate_checks(access_token: string, corporation_id: number) {
    return await api_request<AssociateChecks>(`${API_ENDPOINT}/${corporation_id}/checks`, { token: access_token })
}

export async function start_associate_request(access_token: string, corporation_id: number) {
    return await api_request<AssociateRequest>(API_ENDPOINT, { method: 'POST', token: access_token, body: { corporation_id } })
}

/** For its CEO, and for the people who accept corporations. */
export async function get_associate_request(access_token: string, request_id: number) {
    return await api_request<AssociateRequest>(`${API_ENDPOINT}/requests/${request_id}`, { token: access_token })
}

export async function post_associate_action(access_token: string, request_id: number, body: AssociateActionBody) {
    return await api_request<AssociateRequest>(`${API_ENDPOINT}/requests/${request_id}/action`, { method: 'POST', token: access_token, body })
}
