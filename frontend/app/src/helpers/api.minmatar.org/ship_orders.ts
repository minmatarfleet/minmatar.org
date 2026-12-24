import type { MyShipOrders, ShipOrderCatalog, ShipOrderSupply } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'
import { query_string } from '@helpers/string'

const SHIP_ORDERS = `${import.meta.env.API_URL}/api/market/ship-orders`

/** Fits that can be ordered to a place, with prices; without one, to the first place. */
export const get_ship_catalog = (token: string, destination_id: number | null) =>
    api_request<ShipOrderCatalog>(destination_id ? `${SHIP_ORDERS}?${query_string({ destination_id })}` : SHIP_ORDERS, { token })

export const get_my_ship_orders = (token: string) => api_request<MyShipOrders>(`${SHIP_ORDERS}/mine`, { token })

export const get_ship_order_supply = (token: string) => api_request<ShipOrderSupply>(`${SHIP_ORDERS}/supply`, { token })

/** `price` is the total the pilot saw: a dearer order is refused. */
export const order_ships = (token: string, destination_id: number, ships: { fitting_id: number, quantity: number }[], price: number) =>
    api_request<MyShipOrders>(SHIP_ORDERS, { method: 'POST', token, body: { destination_id, ships, price } })

export const cancel_ship_order = (token: string, order_id: number) =>
    api_request<MyShipOrders>(`${SHIP_ORDERS}/${order_id}`, { method: 'DELETE', token })

/** Opens the order's contract in the pilot's EVE client. */
export const open_ship_order_in_eve = (token: string, order_id: number) =>
    api_request<void>(`${SHIP_ORDERS}/${order_id}/open`, { method: 'POST', token })

export type SupplierAction = 'take' | 'bought' | 'sent' | 'give_back'
export const SUPPLIER_ACTIONS: SupplierAction[] = ['take', 'bought', 'sent', 'give_back']

export const move_ship_order = (token: string, order_id: number, action: SupplierAction) =>
    api_request<ShipOrderSupply>(`${SHIP_ORDERS}/${order_id}`, { method: 'PATCH', token, body: { action } })
