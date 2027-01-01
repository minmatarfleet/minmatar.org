/**
 * The Combat log tab of a finished fleet (docs/fleets/share-the-fight.md):
 * its address, and one log's numbers as the tab shows them.
 */
import type { CombatLog, CombatLogItem, CombatLogMax } from '@dtypes/api.minmatar.org'
import type { FleetCombatLog } from '@dtypes/layout_components'
import { query_string } from '@helpers/string'

export const LOG_TAB = 'combat-log'

/** One log on its fleet's page. */
export const fleet_log_path = (fleet_id: number, log_id: number): string =>
    `/fleets/history/${fleet_id}/?log=${log_id}#${LOG_TAB}`

/** What the tab loads, and answers with again when another pilot is picked. */
export const fleet_log_url = (translatePath: (path: string) => string, fleet_id: number, log_id: number, can_share = false): string =>
    translatePath(`/partials/fleet_combat_log_component/?${query_string({ fleet_id, log: log_id, ...(can_share && { share: 1 }) })}`)

/** The log a link named, or the viewer's own newest, or the first. */
export const open_log = (logs: FleetCombatLog[], wanted: number, user_id: number): FleetCombatLog | null =>
    logs.find(({ id }) => id === wanted) ?? logs.filter((log) => log.user_id === user_id).at(-1) ?? logs[0] ?? null

/** A button per log, by who flew. A pilot's second log gets a number. */
export function log_chips(logs: FleetCombatLog[]): { id: number, name: string, character_id: number }[] {
    const seen = new Map<string, number>()
    return logs.map(({ id, character_name, logger }) => {
        const pilot = character_name || logger.character_name
        const count = (seen.get(pilot) ?? 0) + 1
        seen.set(pilot, count)
        return {
            id,
            name: count > 1 ? `${pilot} ${count}` : pilot,
            // We know the face of whoever shared it, not of their other characters.
            character_id: pilot === logger.character_name ? logger.character_id : 0,
        }
    })
}

/**
 * Who a log line names. Damage: "Rhea Castell[TICK](Maller)". Repairs follow
 * the pilot's overview, often "Hurricane [TICK] [Rhea Castell] -". A name in
 * any other form stays as it is.
 */
export function named(entity: string): { name: string, ship: string } {
    const text = entity.replace(/[\s-]+$/, '').trim()
    const damage = /^(.+?)\s*(?:\[[^\]]*\])?\s*\(([^()]+)\)$/.exec(text)
    if (damage) return { name: damage[1], ship: damage[2] }
    const repair = /^([^[\]]+?)\s*\[.*\[([^\]]+)\]$/.exec(text)
    if (repair) return { name: repair[2], ship: repair[1] }
    return { name: text, ship: '' }
}

export interface LogRow {
    name:   string;
    ship:   string;
    done:   number;
    taken:  number;
    /** Hits, or repair cycles. */
    times:  { done: number, taken: number };
}

export interface LogWeapon {
    name:       string;
    done:       boolean;
    total:      number;
    average:    number;
}

export interface LogBar {
    clock:  string;
    done:   number;
    taken:  number;
}

export interface LogView {
    /** A logistics pilot: their repairs stand where damage done is. */
    repairs:    boolean;
    done:       number;
    taken:      number;
    /** Pilots hit or repaired, and pilots who hit them. */
    done_to:    number;
    taken_from: number;
    hardest:    { damage: number, name: string, ship: string } | null;
    hardest_taken: { damage: number, name: string, ship: string } | null;
    pilots:     LogRow[];
    weapons:    LogWeapon[];
    bars:       LogBar[];
    /** The tallest bar, up or down. */
    peak:       number;
}

/** The log counts per ten seconds; a longer fight joins them until it fits. */
const STEPS = [10, 20, 30, 60, 120, 300, 600, 1200, 1800, 3600, 7200, 21600]
const MAX_BARS = 90

/** "2026.12.01 19:24:10", EVE time, in seconds. */
const seconds = (stamp: string): number => {
    const [, y, mo, d, h, m, s] = /^(\d+)\.(\d+)\.(\d+) (\d+):(\d+):(\d+)$/.exec(stamp) ?? []
    return y ? Date.UTC(+y, +mo - 1, +d, +h, +m, +s) / 1000 : NaN
}

/** The fight over time, quiet moments included. */
export function log_bars(times: CombatLogItem[], repairs: boolean): LogBar[] {
    const ticks = times
        .map((tick) => ({ at: seconds(tick.name), done: repairs ? tick.reps_to : tick.damage_to, taken: tick.damage_from }))
        .filter(({ at }) => !isNaN(at))
    if (ticks.length === 0) return []
    const first = ticks.reduce((least, { at }) => Math.min(least, at), Infinity)
    const last = ticks.reduce((most, { at }) => Math.max(most, at), 0)
    const step = STEPS.find((size) => (last - first) / size < MAX_BARS) ?? Math.ceil((last - first + 1) / MAX_BARS)
    const bars = Array.from({ length: Math.floor((last - first) / step) + 1 }, (_, index) => ({
        clock: new Date((first + index * step) * 1000).toISOString().slice(11, 16),
        done: 0,
        taken: 0,
    }))
    for (const { at, done, taken } of ticks) {
        const bar = bars[Math.floor((at - first) / step)]
        bar.done += done
        bar.taken += taken
    }
    return bars
}

/** The times under the chart: up to five, evenly apart, none twice. */
export const bar_times = (bars: LogBar[]): string[] => {
    const count = Math.min(5, bars.length)
    const picked = Array.from({ length: count }, (_, index) => bars[count === 1 ? 0 : Math.round(index * (bars.length - 1) / (count - 1))].clock)
    return new Set(picked).size === picked.length ? picked : [...new Set([picked[0], picked[picked.length - 1]])]
}

const hit = (event: CombatLogMax | null | undefined) =>
    event && event.damage > 0 ? { damage: event.damage, ...named(event.entity) } : null

export function log_view(log: CombatLog): LogView {
    const repaired = (log.armor_repaired ?? 0) + (log.shield_repaired ?? 0)
    const repairs = repaired > log.damage_done
    const attackers = log.enemies.filter(({ damage_from }) => damage_from > 0)
    const pilots:LogRow[] = repairs ?
        log.repairs.map((row) => ({ ...named(row.name), done: row.repairs_to, taken: 0, times: { done: row.cycles_to, taken: 0 } })) :
        log.enemies.map((row) => ({ ...named(row.name), done: row.damage_to, taken: row.damage_from, times: { done: row.volleys_to, taken: row.volleys_from } }))
    const weapons = (done: boolean): LogWeapon[] => log.weapons
        .map((row) => ({ name: row.name, done, total: done ? row.damage_to : row.damage_from, average: done ? row.avg_to : row.avg_from }))
        .filter(({ total }) => total > 0)
        .sort((a, b) => b.total - a.total)
    const bars = log_bars(log.times, repairs)
    return {
        repairs,
        done: repairs ? repaired : log.damage_done,
        taken: log.damage_taken,
        done_to: pilots.filter(({ done }) => done > 0).length,
        taken_from: attackers.length,
        hardest: repairs ? null : hit(log.max_to),
        hardest_taken: hit(log.max_from),
        pilots: pilots.sort((a, b) => b.done - a.done || b.taken - a.taken),
        weapons: [...weapons(true), ...weapons(false)],
        bars,
        peak: bars.reduce((most, { done, taken }) => Math.max(most, done, taken), 0),
    }
}
