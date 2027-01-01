import { api_request } from '@helpers/api.minmatar.org/client'
import type { MyDualCitizen } from '@dtypes/api.minmatar.org'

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
