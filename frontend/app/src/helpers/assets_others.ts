/** Loads what the Corporation and Alliance tabs show, for the pages and their partials (docs/idle-assets.md). */
import type { AssetPilot, FarDoctrineShips, IdleCapitals, NeededItems } from '@dtypes/api.minmatar.org'
import {
    get_capital_pilots,
    get_doctrine_ship_pilots,
    get_far_doctrine_ships,
    get_idle_capitals,
    get_needed_item_pilots,
    get_needed_items,
    type AssetsScope,
} from '@helpers/api.minmatar.org/idle_assets'
import type { AssetsView } from '@helpers/idle_assets'

export interface OthersAssets {
    scope:      AssetsScope;
    view:       AssetsView;
    capitals?:  IdleCapitals;
    /** A corporation has few enough capitals to list their pilots straight away. */
    pilots?:    AssetPilot[];
    ships?:     FarDoctrineShips;
    items?:     NeededItems;
}

export async function load_others(token: string, scope: AssetsScope, view: AssetsView): Promise<OthersAssets> {
    if (view === 'doctrine-ships') return { scope, view, ships: await get_far_doctrine_ships(token, scope) }
    if (view === 'items') return { scope, view, items: await get_needed_items(token, scope) }
    if (scope === 'alliance') return { scope, view, capitals: await get_idle_capitals(token, scope) }
    const [capitals, pilots] = await Promise.all([get_idle_capitals(token, scope), get_capital_pilots(token, scope)])
    return { scope, view, capitals, pilots }
}

/** Whose they are. `id` is a place for capitals and a type for the rest; without it, every idle capital. */
export function load_pilots(token: string, scope: AssetsScope, view: AssetsView, id?: number): Promise<AssetPilot[]> {
    if (view === 'capitals' || !id) return get_capital_pilots(token, scope, id)
    return view === 'items' ? get_needed_item_pilots(token, scope, id) : get_doctrine_ship_pilots(token, scope, id)
}
