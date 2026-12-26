import type {
    AssetAnswer,
    AssetAskRequest,
    AssetAskResult,
    AssetOrganizer,
    AssetPilot,
    AssetSaleContract,
    AssetsAccess,
    AssetShips,
    AssetsOverview,
    ExportOffer,
    ExportOfferRequest,
    Exports,
    IdleAssets,
    NeededItems,
    ShipsToAsk,
} from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'
import { grouped_by, type AssetsQuery } from '@helpers/assets_overview'

const ASSETS = `${import.meta.env.API_URL}/api/idle-assets`

/** What somebody waits for from the pilot, and their ships to bring to staging. */
export const get_idle_assets = (token: string) => api_request<IdleAssets>(`${ASSETS}/mine`, { token })

export const set_assets_private = (token: string, is_private: boolean) =>
    api_request<{ private: boolean }>(`${ASSETS}/privacy`, { method: 'PUT', token, body: { private: is_private } })

/** Which tabs the viewer has besides their own. */
export const get_assets_access = (token: string) => api_request<AssetsAccess>(`${ASSETS}/access`, { token })

export type AssetsScope = 'corporation' | 'alliance'

function list_params(query: AssetsQuery, extra: Record<string, number> = {}): string {
    const { reason, find, corporation } = query
    const params = new URLSearchParams({ by: grouped_by(query) })
    if (reason) params.set('reason', reason)
    if (find) params.set('find', find)
    if (corporation) params.set('corporation_id', String(corporation))
    for (const [name, value] of Object.entries(extra)) params.set(name, String(value))
    return params.toString()
}

/** Every ship on a tab, in groups, and why ships are idle. */
export const get_assets_overview = (token: string, query: AssetsQuery, offset = 0) =>
    api_request<AssetsOverview>(`${ASSETS}/${query.tab}/overview?${list_params(query, { offset })}`, { token })

/** The ships in one group, and who has them. */
export const get_asset_ships = (token: string, query: AssetsQuery, key: number) =>
    api_request<AssetShips>(`${ASSETS}/${query.tab}/ships?${list_params(query, { key })}`, { token })

/** The idle ones in that group whose pilots can be asked. */
export const get_ships_to_ask = (token: string, query: AssetsQuery, key: number) =>
    api_request<ShipsToAsk>(`${ASSETS}/${query.tab}/ships/ask?${list_params(query, { key })}`, { token })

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
