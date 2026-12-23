import type { ShipHaulingOverview, ShipOfferOptions, ShipsState } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const FREIGHT = `${import.meta.env.API_URL}/api/freight`
const SHIPS = `${FREIGHT}/ships`
const MANAGE = `${FREIGHT}/manage/ships`

type Method = 'POST' | 'PATCH' | 'DELETE'
const change = (token: string, method: Method, url: string, body?: Record<string, unknown>) =>
    api_request<ShipsState>(url, { method, token, ...(body ? { body } : {}) })

/** The Ships tab for this pilot: their ships, haulers, bookings and run. */
export const get_ships = (token: string) => api_request<ShipsState>(SHIPS, { token })

/** The capitals this pilot can offer, and the routes. */
export const get_ship_offer_options = (token: string) => api_request<ShipOfferOptions>(`${SHIPS}/offer`, { token })

export const book_ships = (token: string, run_id: number, item_ids: number[]) =>
    change(token, 'POST', `${SHIPS}/bookings`, { run_id, item_ids })

export const cancel_ship_booking = (token: string, booking_id: number) => change(token, 'DELETE', `${SHIPS}/bookings/${booking_id}`)

/** Opens a help ticket with everything about the booking in it. */
export const get_help_with_booking = (token: string, booking_id: number) => change(token, 'POST', `${SHIPS}/bookings/${booking_id}/help`)

/** The hauler asks a pilot to replace a contract that isn't right. */
export const ask_for_new_contract = (token: string, booking_id: number) => change(token, 'POST', `${SHIPS}/bookings/${booking_id}/ask-again`)

/** Tell the pilot when someone hauls this route; without one, when there is room again. */
export const wait_for_ships = (token: string, route: { origin_id: number, destination_id: number } | null) =>
    change(token, 'POST', `${SHIPS}/waits`, route ?? {})

export const offer_ship_run = (
    token: string,
    offer: { character_id: number, type_id: number, origin_id: number, destination_id: number, leaves_on: string },
) => change(token, 'POST', `${SHIPS}/run`, offer)

export type ShipRunAction = 'day' | 'stop' | 'open' | 'arrive' | 'cancel'
export const SHIP_RUN_ACTIONS: ShipRunAction[] = ['day', 'stop', 'open', 'arrive', 'cancel']

export const change_ship_run = (token: string, action: ShipRunAction, leaves_on?: string) =>
    change(token, 'PATCH', `${SHIPS}/run`, { action, ...(leaves_on ? { leaves_on } : {}) })

/** The "Ship haulers" section of Freight settings, for freight managers. */
export const get_ship_hauling = (token: string) => api_request<ShipHaulingOverview>(MANAGE, { token })

export const patch_ship_hauling = (token: string, settings: Partial<ShipHaulingOverview['settings']>) =>
    api_request<ShipHaulingOverview>(MANAGE, { method: 'PATCH', token, body: settings })

/** Ends a haul no contract will finish: the capital died, or the ships went back another way. */
export const end_ship_haul = (token: string, booking_id: number) =>
    api_request<ShipHaulingOverview>(`${MANAGE}/bookings/${booking_id}/end`, { method: 'POST', token })

export type ShipHaulerAction = 'approve' | 'decline' | 'limit' | 'remove'

export const decide_ship_hauler = (token: string, user_id: number, action: ShipHaulerAction, limit?: number | null) =>
    api_request<ShipHaulingOverview>(`${MANAGE}/haulers/${user_id}`, {
        method: 'PATCH',
        token,
        body: { action, ...(limit != null ? { limit } : {}) },
    })
