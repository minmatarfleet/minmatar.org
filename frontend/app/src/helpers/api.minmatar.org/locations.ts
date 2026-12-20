import type { Location } from '@dtypes/api.minmatar.org'
import { api_response, type ApiToken } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/eveonline/locations`

/**
 * Dedupes concurrent fetches in one render, per viewer: the list depends on who
 * asks. Must not outlive the request (SSR).
 */
const locations_inflight = new Map<string, Promise<Location[]>>()

/**
 * Fetch the locations this viewer may see from the API.
 * Concurrent callers with the same token share one in-flight request; each page
 * load refetches.
 */
export async function get_locations(token?: ApiToken): Promise<Location[]> {
    const key = token || ''
    const inflight = locations_inflight.get(key)
    if (inflight)
        return inflight

    const ENDPOINT = `${API_ENDPOINT}/`

    const request = (async () => {
        try {
            const response = await api_response(ENDPOINT, { token })

            return await response.json() as Location[]
        } catch (error) {
            throw new Error(`Error fetching locations: ${error.message}`, { cause: error.cause });
        } finally {
            locations_inflight.delete(key)
        }
    })()

    locations_inflight.set(key, request)
    return request
}

/**
 * Get locations by their IDs. Filters the full locations list client-side.
 * @param location_ids Array of location IDs to filter by
 * @returns Filtered array of locations matching the provided IDs
 */
export async function get_locations_by_ids(location_ids: number[], token?: ApiToken): Promise<Location[]> {
    const all_locations = await get_locations(token)
    const ids_set = new Set(location_ids)
    return all_locations.filter(location => ids_set.has(location.location_id))
}

/**
 * Get locations filtered by market_active flag.
 * @returns Array of locations where market_active is true
 */
export async function get_market_locations(token?: ApiToken): Promise<Location[]> {
    const all_locations = await get_locations(token)
    return all_locations.filter(location => location.market_active)
}
