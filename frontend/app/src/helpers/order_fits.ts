import type { OrderFitContent } from '@dtypes/api.minmatar.org'

export type FitContentGroupName = OrderFitContent['group']

export interface FitContentGroup {
    group:  FitContentGroupName;
    rows:   OrderFitContent[];
}

const GROUP_ORDER: FitContentGroupName[] = ['module', 'drone', 'cargo']

/** A fitting's contents, grouped as modules, drones and cargo. Empty groups are left out. */
export function fit_content_groups(contents: OrderFitContent[] | null | undefined): FitContentGroup[] {
    const rows = contents ?? []
    return GROUP_ORDER
        .map(group => ({ group, rows: rows.filter(row => row.group === group) }))
        .filter(group => group.rows.length > 0)
}

/** m3 of the fitting for a number of hulls, to one decimal. */
export function fitting_volume(volume_m3: number, hulls: number): number {
    return Math.round(volume_m3 * Math.max(1, hulls) * 10) / 10
}
