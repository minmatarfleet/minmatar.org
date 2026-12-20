import type {
    ManageDeliveryLocation,
    ManageDeliveryLocationAdd,
    ManageDeliveryLocationPatch,
    ManageProductList,
    ManageProduct,
} from '@dtypes/api.minmatar.org'
import { query_string } from '@helpers/string'
import { api_request, api_response } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/industry`

/** Every delivery location, inactive ones an order still uses included. */
export async function get_manage_delivery_locations(access_token: string) {
    return await api_request<ManageDeliveryLocation[]>(`${API_ENDPOINT}/manage/delivery-locations`, {
        token: access_token,
        error: 'Error fetching delivery locations',
    })
}

/** Known locations that do not take industry deliveries yet. */
export async function get_manage_location_candidates(access_token: string, q: string) {
    return await api_request<ManageDeliveryLocation[]>(
        `${API_ENDPOINT}/manage/delivery-location-candidates?${query_string({ q })}`,
        { token: access_token, error: 'Error fetching locations' },
    )
}

export async function add_manage_delivery_location(access_token: string, body: ManageDeliveryLocationAdd) {
    return await api_request<ManageDeliveryLocation>(`${API_ENDPOINT}/manage/delivery-locations`, {
        method: 'POST',
        token: access_token,
        body,
        error: 'Error adding delivery location',
    })
}

export async function patch_manage_delivery_location(
    access_token: string,
    location_id: number,
    body: ManageDeliveryLocationPatch,
) {
    return await api_request<ManageDeliveryLocation>(
        `${API_ENDPOINT}/manage/delivery-locations/${location_id}`,
        { method: 'PATCH', token: access_token, body, error: 'Error updating delivery location' },
    )
}

export async function get_manage_pricing(access_token: string, q: string) {
    return await api_request<ManageProductList>(
        `${API_ENDPOINT}/manage/pricing?${query_string({ q })}`,
        { token: access_token, error: 'Error fetching catalog' },
    )
}

export async function patch_manage_pricing(access_token: string, type_id: number, strategy: string) {
    return await api_request<ManageProduct>(`${API_ENDPOINT}/manage/pricing/${type_id}`, {
        method: 'PATCH',
        token: access_token,
        body: { strategy },
        error: 'Error updating catalog entry',
    })
}

/** An order manager cancels any order. The owner and claimers are told. */
export async function cancel_order(access_token: string, order_id: number, reason: string): Promise<void> {
    await api_response(`${API_ENDPOINT}/orders/${order_id}/cancel`, {
        method: 'POST',
        token: access_token,
        body: { reason },
    })
}
