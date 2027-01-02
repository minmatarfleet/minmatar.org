import type {
    IntelCoalitionBody,
    IntelCoalitionChange,
    IntelCoalitionOptions,
    IntelRecommendationBody,
    IntelRecordBody,
    IntelRecordPatch,
    IntelStandingAgreement,
    IntelStandingBody,
    IntelStandingGroupPage,
    IntelStandingResult,
    IntelStandings,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

// Affiliations: where we stand with other groups and what we know about
// them. The API answers only what this pilot may see.
const STANDINGS = `${import.meta.env.API_URL}/api/intel/standings`

const group_url = (kind: string, id: number) => `${STANDINGS}/${kind}/${id}`

type Method = 'POST' | 'PATCH' | 'PUT' | 'DELETE'
const change = (token: string, method: Method, url: string, body?: object) =>
    api_request<unknown>(url, { method, token, ...(body ? { body } : {}) })

export const get_standings = (token: string) => api_request<IntelStandings>(STANDINGS, { token })

/** Every agreement that holds and this pilot may see, the one that ends first on top. */
export const get_agreements = async (token: string) =>
    (await api_request<{ agreements: IntelStandingAgreement[] }>(`${STANDINGS}/agreements`, { token })).agreements

export const find_groups = async (token: string, q: string, kind?: 'alliance') =>
    (await api_request<{ results: IntelStandingResult[] }>(`${STANDINGS}/search?${new URLSearchParams({ q, ...(kind ? { kind } : {}) })}`, { token })).results

/** What the coalition form offers with these alliances picked so far. */
export const get_coalition_options = (token: string, ids: number[]) =>
    api_request<IntelCoalitionOptions>(`${STANDINGS}/coalitions/options?${new URLSearchParams({ ids: ids.join() })}`, { token })

export const make_coalition = (token: string, body: IntelCoalitionBody) =>
    api_request<{ id: number }>(`${STANDINGS}/coalitions`, { method: 'POST', token, body })

export const change_coalition = (token: string, id: number, body: IntelCoalitionChange) => change(token, 'PATCH', `${STANDINGS}/coalitions/${id}`, body)

export const break_up_coalition = (token: string, id: number) => change(token, 'DELETE', `${STANDINGS}/coalitions/${id}`)

export const leave_coalition = (token: string, id: number, alliance_id: number) =>
    change(token, 'POST', `${STANDINGS}/coalitions/${id}/leave`, { alliance_id })

export const get_standing_group = (token: string, kind: string, id: number) =>
    api_request<IntelStandingGroupPage>(group_url(kind, id), { token })

/** Everyone on the two sides of a campaign, as Friends and Enemies. */
export const start_from_campaign = (token: string, campaign_id: number) => change(token, 'POST', `${STANDINGS}/campaign`, { campaign_id })

export const set_standing = (token: string, kind: string, id: number, body: IntelStandingBody) =>
    change(token, 'PUT', group_url(kind, id), body)

export const remove_standing = (token: string, kind: string, id: number) => change(token, 'DELETE', group_url(kind, id))

export const read_kill_history = (token: string, kind: string, id: number) => change(token, 'POST', `${group_url(kind, id)}/read`)

export const save_record = (token: string, kind: string, id: number, body: IntelRecordBody) =>
    change(token, 'POST', `${group_url(kind, id)}/records`, body)

/** An agreement no longer holds; it is kept. */
export const end_agreement = (token: string, record_id: number) => change(token, 'POST', `${STANDINGS}/records/${record_id}/end`)

export const change_record = (token: string, record_id: number, body: IntelRecordPatch) =>
    change(token, 'PATCH', `${STANDINGS}/records/${record_id}`, body)

export const remove_record = (token: string, record_id: number) => change(token, 'DELETE', `${STANDINGS}/records/${record_id}`)

export const decide_recommendation = (token: string, kind: string, id: number, body: IntelRecommendationBody) =>
    change(token, 'POST', `${group_url(kind, id)}/recommendations`, body)

export const undo_recommendation = (token: string, decision_id: number) => change(token, 'DELETE', `${STANDINGS}/recommendations/${decision_id}`)
