import type { BattleReport, BattleReportSide } from '@dtypes/api.minmatar.org'
import { ship_group_rank } from '@helpers/fleet_fights'

/** One colour token per side, in side order; wraps after the last. */
export const SIDE_COLORS = [
    'var(--fleet-yellow)',
    'var(--alliance-blue-300)',
    'var(--militia-purple-300)',
    'var(--green-300)',
    'var(--fleet-red-300)',
    'var(--fleet-yellow-600)',
    'var(--alliance-blue-600)',
    'var(--militia-purple-600)',
    'var(--green-600)',
    'var(--fleet-red-600)',
]

export const side_color = (index: number): string => SIDE_COLORS[index % SIDE_COLORS.length]

export const side_letter = (index: number): string => String.fromCharCode(65 + (index % 26))

/** The side's biggest group by pilots: its logo stands for the side. */
export function top_group(side: BattleReportSide) {
    let best: BattleReportSide['groups'][number] | null = null
    for (const group of side.groups)
        if (!best || group.pilots > best.pilots) best = group
    return best
}

export interface BrsHull {
    type_id:    number | null;
    name:       string;
    flown:      number;
    lost:       number;
}

export interface BrsHullClass {
    name:       string;
    flown:      number;
    lost:       number;
    hulls:      BrsHull[];
}

/**
 * The hulls a side flew, by class, biggest class first (as br.evetools
 * lists them). A pilot who flew two ships counts once for each; a capsule
 * counts only when it was lost.
 */
export function hull_classes(
    side: BattleReportSide,
    group_of: (type_id: number | null | undefined) => string,
): BrsHullClass[] {
    const hulls = new Map<string, BrsHull & { group: string }>()
    for (const pilot of side.pilots) {
        for (const ship of pilot.ships) {
            const group = group_of(ship.type_id)
            if (group === 'Capsule' && !ship.lost) continue
            const key = `${ship.type_id ?? ship.name}`
            const hull = hulls.get(key) ?? { type_id: ship.type_id ?? null, name: ship.name, flown: 0, lost: 0, group }
            hull.flown += 1
            if (ship.lost) hull.lost += 1
            hulls.set(key, hull)
        }
    }
    const classes = new Map<string, BrsHullClass>()
    for (const { group, ...hull } of hulls.values()) {
        const entry = classes.get(group) ?? { name: group, flown: 0, lost: 0, hulls: [] }
        entry.flown += hull.flown
        entry.lost += hull.lost
        entry.hulls.push(hull)
        classes.set(group, entry)
    }
    for (const entry of classes.values())
        entry.hulls.sort((a, b) => b.flown - a.flown || a.name.localeCompare(b.name))
    return [...classes.values()].sort((a, b) =>
        ship_group_rank(a.name) - ship_group_rank(b.name) || b.flown - a.flown)
}

export interface BrsBar {
    left:   number;
    width:  number;
    height: number;
}

/** The activity strip: ISK lost a minute, every side together, as percentages of the strip. */
export function activity_bars(report: Pick<BattleReport, 'activity' | 'start' | 'end'>): BrsBar[] {
    if (!report.start || !report.end || report.activity.length === 0) return []
    const start = new Date(report.start).getTime()
    const span = Math.max(60_000, new Date(report.end).getTime() - start + 60_000)
    const totals = report.activity.map(minute => minute.isk.reduce((sum, isk) => sum + isk, 0))
    const peak = Math.max(1, ...totals)
    const width = Math.max(0.6, 100 * 60_000 / span)
    return report.activity.map((minute, index) => ({
        left: 100 * (new Date(minute.minute).getTime() - start) / span,
        width,
        height: Math.max(4, 100 * Math.sqrt(totals[index] / peak)),
    }))
}

/**
 * The report's title, or "Battle in Dal, Lantorn" when the creator gave
 * none: its systems, or while it builds the fights' systems, else
 * `fallback`.
 */
export function report_title(
    report: { title: string, systems: { name: string }[], fights?: { systems: { name: string }[] }[] },
    untitled: string,
    fallback: string,
): string {
    if (report.title) return report.title
    const systems = report.systems.length ? report.systems : (report.fights ?? []).flatMap(fight => fight.systems)
    const names = [...new Set(systems.map(system => system.name))]
    return names.length ? untitled.replace('{systems}', names.slice(0, 3).join(', ')) : fallback
}

/** Sides from the edit form: names, and the side each group sits on. */
export function sides_from_form(form: FormData): { name: string, groups: number[] }[] {
    const count = Math.max(1, Math.min(12, parseInt(form.get('side_count')?.toString() ?? '') || 1))
    const sides = Array.from({ length: count }, (_, index) => ({
        name: (form.get(`side_name_${index}`)?.toString() ?? '').trim(),
        groups: [] as number[],
    }))
    for (const [key, value] of form.entries()) {
        const match = /^group_(\d+)$/.exec(key)
        if (!match) continue
        const side = parseInt(value.toString())
        if (Number.isInteger(side) && side >= 0 && side < count)
            sides[side].groups.push(parseInt(match[1]))
    }
    return sides
}
