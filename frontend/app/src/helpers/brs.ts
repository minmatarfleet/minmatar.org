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

export interface BrsCompositionGroup {
    id:             number;
    kind:           string;
    name:           string;
    pilots:         number;
    corporations:   { id: number, name: string, pilots: number }[];
}

/**
 * A team's alliances (and corporations with no alliance), most pilots
 * first, each alliance with the corporations its pilots flew for.
 */
export function team_composition(side: BattleReportSide): BrsCompositionGroup[] {
    return [...side.groups]
        .sort((a, b) => b.pilots - a.pilots || a.name.localeCompare(b.name))
        .map(group => {
            const corporations = new Map<number, { id: number, name: string, pilots: number }>()
            if (group.kind === 'alliance') {
                for (const pilot of side.pilots) {
                    if (pilot.group_id !== group.id || !pilot.corporation_id) continue
                    const entry = corporations.get(pilot.corporation_id) ??
                        { id: pilot.corporation_id, name: pilot.corporation_name || `${pilot.corporation_id}`, pilots: 0 }
                    entry.pilots += 1
                    corporations.set(pilot.corporation_id, entry)
                }
            }
            return {
                id: group.id,
                kind: group.kind,
                name: group.name,
                pilots: group.pilots,
                corporations: [...corporations.values()].sort((a, b) => b.pilots - a.pilots || a.name.localeCompare(b.name)),
            }
        })
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "19 Sep 2026", in EVE time. */
export function battle_date(moment: string): string {
    const date = new Date(moment)
    return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]} ${date.getUTCFullYear()}`
}

/**
 * Where the fight was, for "Battle in {place}": its one system, else the
 * region all its systems are in, else `multiple`. While it builds it reads
 * the fights' systems. A report from the list carries no region, so
 * there several systems are named, up to three.
 */
export function battle_place(
    report: { systems: { name: string }[], region?: string, fights?: { systems: { name: string }[] }[] },
    multiple: string,
): string {
    const systems = report.systems.length ? report.systems : (report.fights ?? []).flatMap(fight => fight.systems)
    const names = [...new Set(systems.map(system => system.name))]
    if (names.length === 0) return ''
    if (names.length === 1) return names[0]
    if (report.region) return report.region
    if (report.region === undefined) return names.slice(0, 3).join(', ')
    return multiple
}

/**
 * The report's title, or "Battle in {place}" when the creator gave none
 * (see `battle_place`), else `fallback`.
 */
export function report_title(
    report: { title: string, systems: { name: string }[], region?: string, fights?: { systems: { name: string }[] }[] },
    untitled: string,
    fallback: string,
    multiple: string = '',
): string {
    if (report.title) return report.title
    const place = battle_place(report, multiple)
    return place ? untitled.replace('{systems}', place) : fallback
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
