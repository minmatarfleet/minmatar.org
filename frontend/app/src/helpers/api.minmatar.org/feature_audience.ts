import type { AudiencePilot, FeatureAudience } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'
import { query_string } from '@helpers/string'

const audience_url = (code: string) => `${import.meta.env.API_URL}/api/features/${encodeURIComponent(code)}/audience`

/** Who can see a feature. For the people who manage it. */
export async function get_feature_audience(access_token: string, code: string) {
    return await api_request<FeatureAudience>(audience_url(code), { token: access_token })
}

export async function set_feature_audience(access_token: string, code: string, audience: FeatureAudience['audience']) {
    return await api_request<FeatureAudience>(audience_url(code), {
        method: 'PATCH',
        token: access_token,
        body: { audience },
    })
}

/** Alliance pilots not on the list yet, by name. */
export async function find_audience_pilots(access_token: string, code: string, q: string) {
    return await api_request<AudiencePilot[]>(`${audience_url(code)}/candidates?${query_string({ q })}`, { token: access_token })
}

export async function add_audience_pilot(access_token: string, code: string, user_id: number) {
    return await api_request<FeatureAudience>(`${audience_url(code)}/pilots`, {
        method: 'POST',
        token: access_token,
        body: { user_id },
    })
}

export async function remove_audience_pilot(access_token: string, code: string, user_id: number) {
    return await api_request<FeatureAudience>(`${audience_url(code)}/pilots/${user_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}
