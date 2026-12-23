import type { SeedingMarketKey, SeedingOrder } from '@dtypes/api.minmatar.org'
import type { ApiToken } from '@helpers/api.minmatar.org/client'
import { get_seeding_orders, patch_seeding_order } from '@helpers/api.minmatar.org/seeding'

/**
 * The orders on their way, or null when the viewer can't make one. The list
 * still shows when they fail to load, without tick boxes.
 */
export async function fetch_seeding_orders(token: ApiToken, market: SeedingMarketKey): Promise<SeedingOrder[] | null> {
    if (!token)
        return null
    try {
        return await get_seeding_orders(token, market)
    } catch (error) {
        console.log(error)
        return null
    }
}

/**
 * The buttons on the pilot's own order: `?action=listed|cancelled|haul&order=`.
 * Returns the error to show above the orders, or the whole response when
 * nothing on the page changes.
 */
export async function run_order_action(token: ApiToken, request: Request): Promise<{ error?: string, response?: Response }> {
    const params = new URL(request.url).searchParams
    const action = params.get('action')
    const order_id = parseInt(params.get('order') ?? '') || 0
    if (request.method !== 'POST' || !token || !order_id)
        return {}

    if (action === 'haul') {
        const form = await request.formData()
        await patch_seeding_order(token, order_id, { haul: form.get('haul') === 'self' ? 'self' : 'freight' })
        return { response: new Response(null, { status: 204 }) }
    }
    if (action !== 'listed' && action !== 'cancelled')
        return {}
    try {
        await patch_seeding_order(token, order_id, { status: action })
        return {}
    } catch (error) {
        return { error: (error as Error).message }
    }
}
