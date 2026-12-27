import type { OrderLocation } from '@dtypes/layout_components'
import type { ApiToken } from '@helpers/api.minmatar.org/client'
import { fetch_orders_by_locations } from '@helpers/fetching/industry'

export type IndustryOrdersPageData = {
    orders_locations: OrderLocation[]
    fetching_error: Error | false
}

export async function load_industry_orders_page(
    access_token: ApiToken,
    no_location_label: string,
    history: boolean = false,
): Promise<IndustryOrdersPageData> {
    try {
        return {
            orders_locations: await fetch_orders_by_locations(access_token, no_location_label, history),
            fetching_error: false,
        }
    } catch (error) {
        return { orders_locations: [], fetching_error: error as Error }
    }
}
