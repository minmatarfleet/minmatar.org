import type { ReactionMode, Reactions } from '@dtypes/api.minmatar.org'
import { query_string } from '@helpers/string'
import { api_request } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/industry/reactions`

/** Every reaction priced at one alliance refinery; the best plan's refinery when none is given. */
export async function get_reactions(refinery?: number | null, mode: ReactionMode = 'sell') {
    const query: Record<string, string> = { mode }
    if (refinery)
        query.refinery = String(refinery)

    return await api_request<Reactions>(`${API_ENDPOINT}?${query_string(query)}`, {
        error: 'Error fetching reactions',
    })
}
