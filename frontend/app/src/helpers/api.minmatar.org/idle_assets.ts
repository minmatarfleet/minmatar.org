import type {
    AllAssets,
    AssetAnswer,
    AssetAskRequest,
    AssetAskResult,
    AssetOrganizer,
    AssetPilot,
    AssetSaleContract,
    AssetsAccess,
    ExportOffer,
    ExportOfferRequest,
    Exports,
    FarDoctrineShips,
    IdleAssets,
    IdleCapitals,
    NeededItems,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const ASSETS = `${import.meta.env.API_URL}/api/idle-assets`

/** The pilot's own idle ships and items. */
export const get_idle_assets = (token: string) => api_request<IdleAssets>(`${ASSETS}/mine`, { token })

/** Every ship of the pilot's own, by place. */
export const get_all_assets = (token: string) => api_request<AllAssets>(`${ASSETS}/mine/everything`, { token })

export const set_assets_private = (token: string, is_private: boolean) =>
    api_request<{ private: boolean }>(`${ASSETS}/privacy`, { method: 'PUT', token, body: { private: is_private } })

/** Which tabs the viewer has besides their own two. */
export const get_assets_access = (token: string) => api_request<AssetsAccess>(`${ASSETS}/access`, { token })

export type AssetsScope = 'corporation' | 'alliance'

export const get_idle_capitals = (token: string, scope: AssetsScope) =>
    api_request<IdleCapitals>(`${ASSETS}/${scope}/capitals`, { token })

/** Whose they are: in one place, or everywhere. */
export const get_capital_pilots = (token: string, scope: AssetsScope, location_id?: number) =>
    api_request<AssetPilot[]>(`${ASSETS}/${scope}/capitals/pilots${location_id ? `?location_id=${location_id}` : ''}`, { token })

export const get_far_doctrine_ships = (token: string, scope: AssetsScope) =>
    api_request<FarDoctrineShips>(`${ASSETS}/${scope}/doctrine-ships`, { token })

export const get_doctrine_ship_pilots = (token: string, scope: AssetsScope, type_id: number) =>
    api_request<AssetPilot[]>(`${ASSETS}/${scope}/doctrine-ships/${type_id}/pilots`, { token })

export const get_needed_items = (token: string, scope: AssetsScope) =>
    api_request<NeededItems>(`${ASSETS}/${scope}/items`, { token })

export const get_needed_item_pilots = (token: string, scope: AssetsScope, type_id: number) =>
    api_request<AssetPilot[]>(`${ASSETS}/${scope}/items/${type_id}/pilots`, { token })

export const ask_for_assets = (token: string, scope: AssetsScope, body: AssetAskRequest) =>
    api_request<AssetAskResult>(`${ASSETS}/${scope}/asks`, { method: 'POST', token, body })

export const answer_asset_ask = (token: string, ask_id: number, answer: AssetAnswer) =>
    api_request<void>(`${ASSETS}/asks/${ask_id}/answer`, { method: 'POST', token, body: { answer } })

export const get_asset_organizers = (token: string) => api_request<AssetOrganizer[]>(`${ASSETS}/organizers`, { token })

export const add_asset_organizer = (token: string, pilot_name: string) =>
    api_request<void>(`${ASSETS}/organizers`, { method: 'POST', token, body: { pilot_name } })

export const remove_asset_organizer = (token: string, user_id: number) =>
    api_request<void>(`${ASSETS}/organizers/${user_id}`, { method: 'DELETE', token })

/** Sell the ticked kinds. The API works out the ships and the price. */
export const accept_asset_offer = (token: string, offer_id: number, type_ids: number[]) =>
    api_request<AssetSaleContract[]>(`${ASSETS}/offers/${offer_id}/accept`, { method: 'POST', token, body: { type_ids } })

export const get_exports = (token: string) => api_request<Exports>(`${ASSETS}/exports`, { token })

export const get_export_offer = (token: string, offer_id: number) => api_request<ExportOffer>(`${ASSETS}/exports/${offer_id}`, { token })

export const make_export_offer = (token: string, body: ExportOfferRequest) =>
    api_request<{ offer_id: number }>(`${ASSETS}/exports`, { method: 'POST', token, body })

export const stop_export_offer = (token: string, offer_id: number) =>
    api_request<void>(`${ASSETS}/exports/${offer_id}/stop`, { method: 'POST', token })
