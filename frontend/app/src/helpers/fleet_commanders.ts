import type { FleetCommander } from '@dtypes/api.minmatar.org'
import { TIMEZONE_FILTERS, timezone_matches, type TimezoneFilter } from '@helpers/timezones'

/**
 * The Fleet Commanders tribe group (#3702): its Members tab shows the
 * commanders in rank tiers instead of the plain roster. Same code as
 * backend/fleets/endpoints/metrics/get_fleet_commanders.py.
 */
export const FLEET_COMMANDERS_GROUP_CODE = 'pulse.fleet-commanders'

export function is_fleet_commanders_group(code: string | null | undefined): boolean {
    return code === FLEET_COMMANDERS_GROUP_CODE
}

/** The members partial's rank editor for this group: its Done reloads the tiers. */
export const COMMANDERS_VIEW = 'commanders'

export function is_commanders_view(params: URLSearchParams): boolean {
    return params.get('view') === COMMANDERS_VIEW
}

export type CommanderFilterId = 'all' | TimezoneFilter

export interface CommanderTier {
    title:      string;
    order:      number;
    commanders: FleetCommander[];
    /** How many of the tier's commanders each filter shows. */
    counts:     Partial<Record<CommanderFilterId, number>>;
}

const UNRANKED_ORDER = Number.MAX_SAFE_INTEGER

const last_led_time = (commander: FleetCommander) => commander.last_led ? new Date(commander.last_led).getTime() : 0

/**
 * The filters a commander shows under: each timezone they play in, or 'none'.
 * A bracket this site doesn't know counts as none, so no commander drops out
 * of every chip but All.
 */
export function commander_filters(commander: FleetCommander): TimezoneFilter[] {
    const filters = TIMEZONE_FILTERS.filter((filter) => timezone_matches(commander.timezone, filter))
    return filters.length > 0 ? filters : ['none']
}

function filter_counts(commanders: FleetCommander[]): Partial<Record<CommanderFilterId, number>> {
    const counts: Partial<Record<CommanderFilterId, number>> = { all: commanders.length }
    for (const commander of commanders)
        for (const filter of commander_filters(commander))
            counts[filter] = (counts[filter] ?? 0) + 1
    return counts
}

/**
 * One tier per rank, highest first; commanders without a rank are the plain
 * tier (`unranked_title`) at the bottom. Inside a tier, most fleets led first,
 * the most recent breaking ties.
 */
export function commander_tiers(commanders: FleetCommander[], unranked_title: string): CommanderTier[] {
    const by_title = new Map<string, CommanderTier>()
    for (const commander of commanders) {
        const title = commander.rank_name ?? unranked_title
        const order = commander.rank_name ? (commander.rank_order ?? UNRANKED_ORDER - 1) : UNRANKED_ORDER
        const tier = by_title.get(title) ?? { title, order, commanders: [], counts: {} }
        tier.commanders.push(commander)
        by_title.set(title, tier)
    }
    const tiers = [...by_title.values()].sort((a, b) => a.order - b.order)
    for (const tier of tiers) {
        tier.commanders.sort((a, b) =>
            (b.fleets_total ?? 0) - (a.fleets_total ?? 0) ||
            last_led_time(b) - last_led_time(a)
        )
        tier.counts = filter_counts(tier.commanders)
    }
    return tiers
}

export interface CommanderFilter {
    id:     CommanderFilterId;
    count:  number;
}

/**
 * The timezone chips above the tiers: All, then each timezone someone plays
 * in (USTZ, EUTZ, AUTZ, then No TZ yet). None when they would all show the
 * same commanders.
 */
export function commander_timezone_filters(commanders: FleetCommander[]): CommanderFilter[] {
    const counts = filter_counts(commanders)
    const zones = TIMEZONE_FILTERS
        .map((id) => ({ id, count: counts[id] ?? 0 }))
        .filter((filter) => filter.count > 0)
    if (zones.length === 0 || zones.every((filter) => filter.count === commanders.length))
        return []
    return [{ id: 'all', count: commanders.length }, ...zones]
}
