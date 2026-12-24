import type { FeatureCharacter } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const characters_url = (code: string) => `${import.meta.env.API_URL}/api/features/${encodeURIComponent(code)}/characters`

/** The characters added to a feature in testing. For the people who manage it. */
export async function get_feature_characters(access_token: string, code: string) {
    return await api_request<FeatureCharacter[]>(characters_url(code), { token: access_token })
}

export async function add_feature_character(access_token: string, code: string, character_name: string) {
    return await api_request<FeatureCharacter[]>(characters_url(code), {
        method: 'POST',
        token: access_token,
        body: { character_name },
    })
}

export async function remove_feature_character(access_token: string, code: string, character_id: number) {
    return await api_request<FeatureCharacter[]>(`${characters_url(code)}/${character_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}
