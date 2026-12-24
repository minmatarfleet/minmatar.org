import type { LoyaltyCurrencyPatch, LoyaltySettingsCurrency } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/industry/loyalty/settings`

/** Every LP corp's prices, or null when the user may not edit them. */
export async function get_loyalty_settings(access_token: string) {
    return await api_request<LoyaltySettingsCurrency[]>(API_ENDPOINT, { token: access_token, allow: [403] })
}

export async function patch_loyalty_currency(access_token: string, id: number, payload: LoyaltyCurrencyPatch) {
    return await api_request<LoyaltySettingsCurrency>(`${API_ENDPOINT}/currencies/${id}`, {
        method: 'PATCH',
        token: access_token,
        body: payload,
    })
}
