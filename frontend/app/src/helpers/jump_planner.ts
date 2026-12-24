import type { JumpKiller, JumpOtherSystem, JumpPlan, JumpRoute, JumpShips, JumpStop } from '@dtypes/api.minmatar.org'
import { ask_for_cynos, get_jump_route, get_jump_ships, take_back_cynos, watch_undock } from '@helpers/api.minmatar.org/universe'
import { query_string } from '@helpers/string'

/** The address links and messages use. It opens the tab on Universe. */
export const JUMP_PLANNER_PATH = '/universe/jump-planner/'
/** The planner's tab on Universe. */
export const JUMP_PLANNER_TAB = 'jumps'
export const JUMP_PLANNER_ID = 'jump-planner'

type Translate = (key: any) => string
type DockStatus = JumpStop['dock']

/** What the page's address says. Everything else is worked out by the backend. */
export interface JumpChoice {
    ship:     number;
    /** Whose ship and skills; 0 for a ship the pilot doesn't own. */
    pilot:    number;
    /** 0 for where the ship is. */
    from:     number;
    to:       number;
    /** EVE time, `19:20`. */
    at:       string;
    /** Minutes the pilot typed, or null to read it from EVE. */
    fatigue:  number | null;
    stops:    number[];
    plan:     string;
    /** The stop that is open, from 0; -1 for none. */
    open:     number;
}

const PLANS = ['straight', 'rest_one', 'rest_all', 'leave_later', 'rest_first']
const MAX_FATIGUE = 300

const number_of = (value: string | null): number => {
    const parsed = Number(value)
    return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : 0
}

/** `40`, `40 min`, `1:20`, `1 h 20`, `2h`: minutes, or null when it says nothing we can read. */
export function parse_fatigue(text: string | null | undefined): number | null {
    const value = (text ?? '').trim().toLowerCase()
    if (/^(none|no|-)$/.test(value)) return 0
    const minutes = /^(\d{1,3})\s*(?:m|min|minutes)?$/.exec(value)
    if (minutes) return Math.min(Number(minutes[1]), MAX_FATIGUE)
    const hours = /^(\d{1,2})\s*(?::|h|hours?)\s*(?:(\d{1,2})\s*(?:m|min|minutes)?)?$/.exec(value)
    if (hours) return Math.min(Number(hours[1]) * 60 + Number(hours[2] ?? 0), MAX_FATIGUE)
    return null
}

/** `19:20`, `1920` or `7:05` as `19:20`; empty when it isn't a time. */
function parse_clock(text: string | null): string {
    const [, hour, minute] = /^(\d{1,2})[:.]?(\d{2})$/.exec((text ?? '').trim()) ?? []
    return hour && Number(hour) < 24 && Number(minute) < 60 ? `${hour.padStart(2, '0')}:${minute}` : ''
}

/** The page's query, tidied. `fatigue_eve` is what the field held when it came from EVE: unchanged, it is read again. */
export function parse_jump_choice(params: URLSearchParams): JumpChoice {
    const typed = params.get('fatigue')
    const from_eve = params.get('fatigue_eve')
    const plan = params.get('plan') ?? ''
    return {
        ship:    number_of(params.get('ship')),
        pilot:   number_of(params.get('pilot')),
        from:    number_of(params.get('from')),
        to:      number_of(params.get('to')),
        at:      parse_clock(params.get('at')),
        fatigue: from_eve !== null && from_eve === typed ? null : parse_fatigue(typed),
        stops:   (params.get('stops') ?? '').split(',').map(number_of).filter(Boolean).slice(0, 30),
        plan:    PLANS.includes(plan) ? plan : '',
        open:    params.has('open') && /^\d{1,2}$/.test(params.get('open') ?? '') ? Number(params.get('open')) : -1,
    }
}

/** The query for a choice, with only what isn't the default. */
export function jump_query(choice: Partial<JumpChoice>): string {
    const query: Record<string, string> = {}
    for (const key of ['ship', 'pilot', 'from', 'to'] as const)
        if (choice[key]) query[key] = String(choice[key])
    if (choice.at) query.at = choice.at
    if (choice.fatigue !== null && choice.fatigue !== undefined) query.fatigue = String(choice.fatigue)
    if (choice.stops?.length) query.stops = choice.stops.join(',')
    if (choice.plan && choice.plan !== 'straight') query.plan = choice.plan
    if (choice.open !== undefined && choice.open >= 0) query.open = String(choice.open)
    return query_string(query)
}

/** Universe with the planner's tab open on a choice (a query, without its `?`). */
export const jump_tab_path = (query: string): string =>
    `/universe/${query ? `?${query}` : ''}#${JUMP_PLANNER_TAB}`

/** The stops on the way with the one at `index` swapped, as system ids. */
export const swap_stop = (stops: JumpStop[], index: number, system_id: number): number[] =>
    stops.slice(0, -1).map((stop, position) => position === index ? system_id : stop.system_id)

/** `6:48`. */
export function format_red(seconds: number): string {
    return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

/** `15 min`, `1 h 16`, `5 h`. */
export function format_minutes(minutes: number): string {
    const hours = Math.floor(minutes / 60)
    const rest = minutes % 60
    if (hours === 0) return `${rest} min`
    return rest === 0 ? `${hours} h` : `${hours} h ${String(rest).padStart(2, '0')}`
}

/** EVE time from the API's UTC timestamp. */
export const eve_clock = (iso: string): string => new Date(iso).toISOString().slice(11, 16)

/** How much of the longest red timer (30 minutes) this one is. */
export const red_share = (seconds: number): number => Math.min(100, Math.round(seconds / 18))

export function plan_label(plan: JumpPlan, stop_count: number, t: Translate): string {
    if (plan.key === 'rest_one') return t('jump_planner.plan.rest_one').replace('~SYSTEM', plan.rest_system_name)
    if (plan.key === 'leave_later') return t('jump_planner.plan.leave_later').replace('~TIME', eve_clock(plan.leaves))
    if (plan.key === 'rest_all') return t(stop_count === 3 ? 'jump_planner.plan.rest_both' : 'jump_planner.plan.rest_all')
    return t(`jump_planner.plan.${plan.key}`)
}

/** Where the ship goes at a stop: the best station, or what the pilot has to do instead. */
export function dock_label(dock: DockStatus, dock_name: string, rests: boolean, t: Translate): string {
    if (dock === 'docks') return dock_name
    if (dock === 'kicks_out') return t('jump_planner.dock.kicks_out')
    if (dock === 'held' && !rests) return t('jump_planner.dock.held')
    return t('jump_planner.dock.log_off')
}

export type CynoState = { pilot: { id: number, name: string } } | { text: string, faded: boolean }

/** Who lights at a stop, or how far asking got, or how many could. */
export function cyno_state({ asked, cyno_pilots }: Pick<JumpStop, 'asked' | 'cyno_pilots'>, t: Translate): CynoState {
    if (asked?.character_id) return { pilot: { id: asked.character_id, name: asked.character_name } }
    if (asked && asked.unanswered === 0) return { text: t('jump_planner.cyno.all_no'), faded: true }
    if (asked) return { text: t('jump_planner.cyno.asked').replace('~COUNT', String(asked.asked)), faded: true }
    return { text: String(cyno_pilots), faded: cyno_pilots === 0 }
}

/** `4 pilots`. */
export const count_of = (count: number, key: 'pilots' | 'can_light' | 'short', t: Translate): string =>
    t(`jump_planner.cyno.${key}${count === 1 ? '_one' : ''}`).replace('~COUNT', String(count))

/** `3 capitals, 1 force recon`. */
export function killer_label(killer: JumpKiller, t: Translate): string {
    const parts: [number, string][] = [
        [killer.capitals, killer.capitals === 1 ? 'capital' : 'capitals'],
        [killer.force_recons, killer.force_recons === 1 ? 'force_recon' : 'force_recons'],
        [killer.black_ops, 'black_ops'],
    ]
    return parts
        .filter(([count]) => count > 0)
        .map(([count, key]) => t(`jump_planner.killed.${key}`).replace('~COUNT', String(count)))
        .join(', ')
}

export const chosen_plan = (route: JumpRoute): JumpPlan | undefined =>
    route.plans.find(plan => plan.key === route.plan) ?? route.plans[0]

/* The map. Positions come in light years; the box they are drawn in is 100 wide and 80 high. */

export const MAP_WIDTH = 100
export const MAP_HEIGHT = 80
const MAP_MARGIN = 5

export interface MapPoint { x: number; y: number }

export interface MapNode extends MapPoint {
    name:   string;
    closed: boolean;
    /** Which side of the dot the name goes. */
    side:   'left' | 'right';
}

export interface MapLeg {
    path:  string;
    label: MapPoint;
    ly:    number;
}

export interface JumpMap {
    nodes:    MapNode[];
    legs:     MapLeg[];
    /** Every system around, as one SVG path of dots for each holder. */
    systems:  { other: string; amarr: string; minmatar: string };
    /** For each stop, rings around the systems that could be it instead. */
    in_range: string[];
}

const rounded = (value: number) => Math.round(value * 10) / 10
const dots = (points: MapPoint[]) => points.map(point => `M${rounded(point.x)} ${rounded(point.y)}h0`).join('')

/** Where everything on the map goes, or null when there is nothing to show. */
export function jump_map(route: JumpRoute): JumpMap | null {
    const ends = route.stops.length > 0
        ? [route.origin, ...route.stops]
        : [route.origin, route.stuck ? null : route.destination]
    const points = ends.filter(point => point !== null && point !== undefined)
    if (points.length === 0) return null

    const xs = points.map(point => point.x)
    const ys = points.map(point => point.y)
    const width = Math.max(...xs) - Math.min(...xs) + 2 * MAP_MARGIN
    const height = Math.max(...ys) - Math.min(...ys) + 2 * MAP_MARGIN
    const scale = Math.min(MAP_WIDTH / width, MAP_HEIGHT / height)
    const middle = { x: (Math.max(...xs) + Math.min(...xs)) / 2, y: (Math.max(...ys) + Math.min(...ys)) / 2 }
    const place = (point: MapPoint): MapPoint => ({
        x: (point.x - middle.x) * scale + MAP_WIDTH / 2,
        y: (point.y - middle.y) * scale + MAP_HEIGHT / 2,
    })

    const placed = points.map(place)
    const nodes: MapNode[] = points.map((point, index) => {
        const at = placed[index]
        // A name covers about a third of the map: to the right, unless it would run out of it or over another stop.
        const crowded = placed.some((other, i) => i !== index && other.x >= at.x && other.x - at.x < 30 && Math.abs(other.y - at.y) < 7)
        return { ...at, name: point.system_name, closed: point.closed, side: at.x > 68 || (crowded && at.x > 32) ? 'left' : 'right' }
    })
    const legs: MapLeg[] = route.stops.map((stop, index) => {
        const [from, to] = [placed[index], placed[index + 1]]
        const bend = index % 2 === 0 ? 0.14 : -0.14
        const control = {
            x: (from.x + to.x) / 2 + (to.y - from.y) * bend,
            y: (from.y + to.y) / 2 - (to.x - from.x) * bend,
        }
        return {
            path:  `M${rounded(from.x)} ${rounded(from.y)}Q${rounded(control.x)} ${rounded(control.y)} ${rounded(to.x)} ${rounded(to.y)}`,
            label: { x: (from.x + to.x + 2 * control.x) / 4, y: (from.y + to.y + 2 * control.y) / 4 },
            ly:    stop.ly,
        }
    })
    const held = (side: string | null) => route.map.filter(system => (system.held_by ?? null) === side).map(place)
    const ring = (other: JumpOtherSystem) => {
        const { x, y } = place(other)
        return `M${rounded(x - 1)} ${rounded(y)}a1 1 0 1 0 2 0a1 1 0 1 0 -2 0`
    }
    return {
        nodes,
        legs,
        systems:  { other: dots(held(null)), amarr: dots(held('amarr')), minmatar: dots(held('minmatar')) },
        in_range: route.stops.map(stop => stop.others.map(ring).join('')),
    }
}

/** Everything the page shows, asked once by the page and by its partial. */
export interface JumpPage {
    choice: JumpChoice;
    ships:  JumpShips;
    /** Null while the pilot still picks a ship. */
    route:  JumpRoute | null;
    /** Why the last button did nothing. */
    failed?: string;
}

/** A choice as the backend's fields, without what it works out itself. */
const route_fields = (choice: JumpChoice) => ({
    ship_type_id: choice.ship,
    ...(choice.pilot && { character_id: choice.pilot }),
    ...(choice.from && { from_system_id: choice.from }),
    ...(choice.to && { to_system_id: choice.to }),
    ...(choice.at && { leaving: choice.at }),
    ...(choice.fatigue !== null && { fatigue: choice.fatigue }),
    ...(choice.stops.length && { stops: choice.stops.join(',') }),
    ...(choice.plan && { plan: choice.plan }),
})

/** What the page's buttons do. Throws the API's error, which says why not. */
export async function run_jump_action(auth_token: string, params: URLSearchParams, form: FormData): Promise<void> {
    const choice = parse_jump_choice(params)
    const action = form.get('action')
    if (action === 'ask')
        await ask_for_cynos(auth_token, {
            ...route_fields(choice),
            system_ids: form.getAll('systems').map(value => number_of(String(value))).filter(Boolean),
            // The answers link to the route, with no stop open.
            query: jump_query({ ...choice, open: -1 }),
        })
    if (action === 'take_back')
        await take_back_cynos(auth_token, number_of(String(form.get('ask_id'))))
    if (action === 'watch')
        await watch_undock(auth_token, { ship_type_id: choice.ship, character_id: choice.pilot, system_id: choice.from })
}

export async function load_jump_page(auth_token: string, params: URLSearchParams): Promise<JumpPage> {
    const choice = parse_jump_choice(params)
    const ships = await get_jump_ships(auth_token)
    const [first] = ships.owned
    if (!choice.ship && first && !params.has('try')) {
        choice.ship = first.type_id
        choice.pilot = first.character_id
        choice.from = first.system?.system_id ?? 0
    }
    // Someone else's link: their route, without their pilot.
    if (!ships.owned.some(ship => ship.character_id === choice.pilot)) choice.pilot = 0
    if (!choice.ship) return { choice, ships, route: null }

    const route = await get_jump_route(auth_token, query_string(route_fields(choice)))
    // Stops picked for another ship or destination were picked again.
    if (choice.stops.join() !== route.stops.slice(0, -1).map(stop => stop.system_id).join()) choice.stops = []
    if (choice.open >= route.stops.length) choice.open = -1
    return { choice, ships, route }
}
