/**
 * What a finished fleet's Participants tab shows: the hulls flown and lost,
 * and each pilot's ship lane along the fleet's time axis. Pure functions over
 * the /participants payload, so the tab renders on the server.
 */
import type { FleetParticipants } from '@helpers/api.minmatar.org/fleets'
import { eve_clock } from '@helpers/fleet_fights'

type Person = FleetParticipants['roster'][number]
type Character = Person['characters'][number]

const MINUTE_MS = 60 * 1000
const CAPSULE_TYPE_IDS = new Set([670, 33328])
/** A ship needs this share of the lane before its icon is drawn. */
const ICON_MIN_WIDTH = 2.5

export interface Span {
    start:  number;
    end:    number;
}

export interface LaneSegment {
    left:           number;
    width:          number;
    pod:            boolean;
    ship_type_id:   number;
    title:          string;
    /** Draw the ship's icon where it starts. */
    icon:           boolean;
}

export interface LaneMark {
    left:   number;
    title:  string;
}

export const is_pod = (ship_type_id: number) => CAPSULE_TYPE_IDS.has(ship_type_id)

const ms = (moment: string | Date) => new Date(moment).getTime()

/** The time every lane covers: first join to last seen. */
export function participants_span(participants: Pick<FleetParticipants, 'in_fleet' | 'roster'>): Span | null {
    const moments = [
        ...participants.in_fleet.map(point => ms(point.at)),
        ...participants.roster.flatMap(person => person.characters.flatMap(c => [ms(c.joined), ms(c.left)])),
    ]
    if (moments.length === 0) return null
    const start = Math.min(...moments)
    const end = Math.max(...moments)
    return { start, end: Math.max(end, start + MINUTE_MS) }
}

/** Where a moment falls along the span, in percent. */
export function span_position(span: Span, moment: string | Date | number): number {
    const at = typeof moment === 'number' ? moment : ms(moment)
    return Math.min(100, Math.max(0, 100 * (at - span.start) / (span.end - span.start)))
}

/** Half-hour ticks in EVE time, hourly once the fleet ran past four hours. */
export function time_ticks(span: Span): { label: string, left: number }[] {
    const step = (span.end - span.start > 4 * 60 * MINUTE_MS ? 60 : 30) * MINUTE_MS
    const ticks: { label: string, left: number }[] = []
    for (let at = Math.ceil(span.start / step) * step; at <= span.end; at += step) {
        ticks.push({ label: eve_clock(new Date(at)), left: span_position(span, at) })
    }
    return ticks
}

/** A character's ships along the span: icons where a ship starts. */
export function ship_lane(character: Character, span: Span): { segments: LaneSegment[], losses: LaneMark[] } {
    const segments = character.ships.map(ship => {
        const left = span_position(span, ship.start)
        const width = Math.max(0.3, span_position(span, ship.end) - left)
        const pod = is_pod(ship.ship_type_id)
        return {
            left,
            width,
            pod,
            ship_type_id: ship.ship_type_id,
            title: `${ship.ship_name} ${eve_clock(ship.start)}–${eve_clock(ship.end)}`,
            icon: !pod && width >= ICON_MIN_WIDTH,
        }
    })
    const losses = (character.lost_at ?? []).map(at => ({ left: span_position(span, at), title: eve_clock(at) }))
    return { segments, losses }
}

export interface HullFlown {
    ship_type_id:   number;
    ship_name:      string;
    /** Characters who flew it. */
    count:          number;
    lost:           number;
}

/**
 * Every hull the fleet flew, most flown first. A fleet that reshipped comes
 * in phases: a pilot counts once per hull, and in each hull they changed to.
 */
export function hulls_flown(participants: Pick<FleetParticipants, 'phases' | 'roster'>): HullFlown[] {
    const hulls = new Map<number, HullFlown & { pilots: Set<number>, unnamed: number }>()
    for (const { ship_type_id, ship_name, count, pilots } of participants.phases.flatMap(phase => phase.hulls)) {
        const hull = hulls.get(ship_type_id) ?? { ship_type_id, ship_name, count: 0, lost: 0, pilots: new Set<number>(), unnamed: 0 }
        pilots.forEach(pilot => hull.pilots.add(pilot.character_id))
        hull.unnamed = Math.max(hull.unnamed, count - pilots.length)
        hulls.set(ship_type_id, hull)
    }
    for (const character of participants.roster.flatMap(person => person.characters)) {
        for (const lost_at of character.lost_at ?? []) {
            // The last ship they had boarded by then, pods aside.
            const ship = character.ships.filter(ship => !is_pod(ship.ship_type_id) && ms(ship.start) <= ms(lost_at)).at(-1)
            const hull = hulls.get(ship?.ship_type_id ?? character.ship_type_id)
            if (hull) hull.lost += 1
        }
    }
    return [...hulls.values()]
        .map(({ pilots, unnamed, ...hull }) => ({ ...hull, count: pilots.size + unnamed }))
        .sort((a, b) => b.count - a.count || a.ship_name.localeCompare(b.ship_name))
}

/** Every character who flew, most kills first; join order breaks ties. */
export function who_flew(roster: Person[]): Character[] {
    return roster.flatMap(person => person.characters).sort((a, b) => (b.kills ?? 0) - (a.kills ?? 0))
}
