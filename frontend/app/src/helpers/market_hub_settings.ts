import type { MarketHub } from '@dtypes/api.minmatar.org'
import type { TranslationKey } from '@helpers/i18n'

type Translate = (key: TranslationKey) => string

function counted(t: Translate, count: number, one: TranslationKey, many: TranslationKey) {
    return count === 1 ? t(one) : t(many).replace('~COUNT', String(count))
}

/**
 * "1 doctrine fit · 2 fitting items · 3 items": the Keep in stock summary.
 * Kinds at zero are left out ("· 0 items" reads as a fault); with nothing at
 * all it says "0 items".
 */
export function hub_stock_summary(t: Translate, contracts: number, fittings: number, items: number): string {
    const parts = [
        contracts > 0 ? counted(t, contracts, 'admin_hubs.count_contracts_one', 'admin_hubs.count_contracts') : '',
        fittings > 0 ? counted(t, fittings, 'admin_hubs.count_fittings_one', 'admin_hubs.count_fittings') : '',
        items > 0 ? counted(t, items, 'admin_hubs.count_items_one', 'admin_hubs.count_items') : '',
    ].filter(Boolean)
    return parts.length > 0 ? parts.join(' · ') : counted(t, 0, 'admin_hubs.count_items_one', 'admin_hubs.count_items')
}

/** A hub's short name: its system, as nobody says the full name of a station. */
export const market_hub_title = (hub: Pick<MarketHub, 'solar_system_name' | 'short_name' | 'location_name'>) =>
    hub.solar_system_name || hub.short_name || hub.location_name
