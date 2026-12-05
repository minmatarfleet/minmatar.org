import type { AffiliationCorporationMatch, AffiliationImpact, AffiliationTypeDetail, AffiliationTypeSummary } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

// The affiliation types page (People Team, #3004). null when refused or unknown.
const API_ENDPOINT = `${import.meta.env.API_URL}/api/eveonline/corporations/affiliation-types`

export async function get_affiliation_types(access_token: string) {
    return await api_request<AffiliationTypeSummary[]>(API_ENDPOINT, { token: access_token, allow: [403] })
}

export async function get_affiliation_type(access_token: string, affiliation_id: number) {
    return await api_request<AffiliationTypeDetail>(`${API_ENDPOINT}/${affiliation_id}`, {
        token: access_token,
        allow: [403, 404],
    })
}

export async function search_affiliation_corporations(access_token: string, affiliation_id: number, query: string) {
    return await api_request<AffiliationCorporationMatch[]>(
        `${API_ENDPOINT}/${affiliation_id}/corporation-search?${new URLSearchParams({ q: query })}`,
        { token: access_token, allow: [403, 404] },
    )
}

/** What adding or removing the corporation would do; changes nothing. */
export async function get_affiliation_impact(
    access_token: string,
    affiliation_id: number,
    corporation_id: number,
    action: 'add' | 'remove',
) {
    const query = new URLSearchParams({ corporation_id: String(corporation_id), action })
    return await api_request<AffiliationImpact>(`${API_ENDPOINT}/${affiliation_id}/impact?${query}`, {
        token: access_token,
        allow: [403, 404],
    })
}
