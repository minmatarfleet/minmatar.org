import type { SourcingState } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const SOURCING = `${import.meta.env.API_URL}/api/market/sourcing`

export const get_sourcing = (token: string) => api_request<SourcingState>(SOURCING, { token })

export const post_sourcing = (token: string, items: { type_id: number, quantity: number }[]) =>
    api_request<SourcingState>(`${SOURCING}/postings`, { method: 'POST', token, body: { items } })

/** `price` is what one pays, as the pilot saw it: a lower one is refused. */
export const claim_sourcing = (token: string, item_id: number, quantity: number, price: number) =>
    api_request<SourcingState>(`${SOURCING}/items/${item_id}/claims`, { method: 'POST', token, body: { quantity, price } })

export const give_back_sourcing = (token: string, claim_id: number) =>
    api_request<SourcingState>(`${SOURCING}/claims/${claim_id}`, { method: 'DELETE', token })
