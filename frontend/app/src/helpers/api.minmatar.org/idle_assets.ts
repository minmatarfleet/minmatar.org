import type { AllAssets, IdleAssets } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'

const ASSETS = `${import.meta.env.API_URL}/api/idle-assets`

/** The pilot's own idle ships and items. */
export const get_idle_assets = (token: string) => api_request<IdleAssets>(`${ASSETS}/mine`, { token })

/** Every ship of the pilot's own, by place. */
export const get_all_assets = (token: string) => api_request<AllAssets>(`${ASSETS}/mine/everything`, { token })

export const set_assets_private = (token: string, is_private: boolean) =>
    api_request<{ private: boolean }>(`${ASSETS}/privacy`, { method: 'PUT', token, body: { private: is_private } })
