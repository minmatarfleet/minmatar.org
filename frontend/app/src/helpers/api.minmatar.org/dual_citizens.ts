import { api_request } from '@helpers/api.minmatar.org/client'
import type { DualCitizenState, MyDualCitizen } from '@dtypes/api.minmatar.org'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/dual-citizens`

export async function get_my_dual_citizen(access_token: string) {
    return await api_request<MyDualCitizen>(`${API_ENDPOINT}/me`, {
        token: access_token,
        error: 'Error fetching your dual citizen character',
    })
}

/** Link a character that is already on the account. */
export async function link_dual_citizen(access_token: string, character_id: number) {
    return await api_request<MyDualCitizen>(`${API_ENDPOINT}/me/character`, {
        method: 'POST',
        token: access_token,
        body: { character_id },
    })
}

/** "I'm not a dual citizen", sent to the pilot's CEO. */
export async function answer_dual_citizen(access_token: string, answer: string) {
    return await api_request<MyDualCitizen>(`${API_ENDPOINT}/me/answer`, {
        method: 'POST',
        token: access_token,
        body: { answer },
    })
}

const member_endpoint = (corporation_id: number, character_id: number) =>
    `${API_ENDPOINT}/corporations/${corporation_id}/members/${character_id}`
const applicant_endpoint = (application_id: number) => `${API_ENDPOINT}/applications/${application_id}`

async function change_flag(access_token: string, endpoint: string, reason: string | null) {
    return await api_request<DualCitizenState>(endpoint, {
        method: reason === null ? 'DELETE' : 'POST',
        token: access_token,
        ...(reason === null ? {} : { body: { reason } }),
    })
}

/** Flag a member with a reason, or remove the flag with null. Leadership and recruiters. */
export const change_member_dual_citizen = (access_token: string, corporation_id: number, character_id: number, reason: string | null) =>
    change_flag(access_token, member_endpoint(corporation_id, character_id), reason)

/** The same for an applicant, for who reviews the application. */
export const change_applicant_dual_citizen = (access_token: string, application_id: number, reason: string | null) =>
    change_flag(access_token, applicant_endpoint(application_id), reason)

export async function get_applicant_dual_citizen(access_token: string, application_id: number) {
    return await api_request<DualCitizenState>(applicant_endpoint(application_id), {
        token: access_token,
        error: "Error fetching the applicant's dual citizen character",
    })
}
