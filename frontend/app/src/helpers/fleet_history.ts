/**
 * What fleet history says about each fleet (docs/design/past-fleets/README.md).
 * The list says which fleets tracked mining, so a missing result can't turn a
 * mining fleet into a fight.
 */
import type { FleetResult, FleetResultOre } from '@helpers/api.minmatar.org/fleets'
import type { FleetItem } from '@dtypes/layout_components'

import { MINING_GROUP_CODE } from './mining_month'

export type RowResult =
    | { kind: 'mining', volume_m3: number, isk: number, ores: FleetResultOre[] }
    | { kind: 'fight', destroyed: number, lost: number, share: number }
    | { kind: 'none' }

export function row_result(fleet: FleetItem, result: FleetResult | null): RowResult {
    if (fleet.track_mining) {
        const mining = result?.mining
        return mining ?
            { kind: 'mining', volume_m3: mining.volume_m3, isk: mining.isk_estimate, ores: mining.ores } :
            { kind: 'none' }
    }

    const destroyed = result?.isk_destroyed ?? 0
    const lost = result?.isk_lost ?? 0
    if (destroyed + lost === 0)
        return { kind: 'none' }

    return { kind: 'fight', destroyed, lost, share: Math.round(100 * destroyed / (destroyed + lost)) }
}

export function history_totals(tracked: FleetItem[], results: Record<number, FleetResult>) {
    const totals = { fleets: tracked.length, destroyed: 0, lost: 0, mined_m3: 0, mined_isk: 0 }

    for (const fleet of tracked) {
        const row = row_result(fleet, results[fleet.id] ?? null)
        if (row.kind === 'fight') {
            totals.destroyed += row.destroyed
            totals.lost += row.lost
        }
        if (row.kind === 'mining') {
            totals.mined_m3 += row.volume_m3
            totals.mined_isk += row.isk
        }
    }

    return totals
}

/** The list opened from a mining group's page. One fleet that didn't mine doesn't change it. */
export function is_mining_list(host_group_id: number | null, tracked: FleetItem[]): boolean {
    return host_group_id !== null && tracked.some(fleet => fleet.host_group?.code === MINING_GROUP_CODE)
}
