/**
 * What the fleet page shows about ships: the roles pilots pick from, who is
 * coming in what, and what the viewer brings. The page and the partial that
 * saves a change (fleet_ship_volunteers_component) load it the same way, so
 * every piece on the page updates together.
 */
import type { FleetUI } from '@dtypes/layout_components'
import type { SummaryCharacter } from '@dtypes/api.minmatar.org'
import {
    get_fleet_coming,
    get_fleet_composition,
    get_fleet_roles,
    get_fleet_ship_volunteers,
    get_fleet_targets,
    get_my_target_hangar,
    type FleetComing,
    type FleetComingCharacter,
    type FleetCompositionEntry,
    type FleetRoleCoverage,
    type FleetShipVolunteer,
    type MyTargetHangar,
    type ShipTargetProgress,
} from '@helpers/api.minmatar.org/fleets'
import { get_characters_summary_sorted } from '@helpers/fetching/characters'
import { composition_groups, listed_once } from '@helpers/fleet_ships'
import { short_fit_name, type DoctrineGroupKey } from '@helpers/doctrine_groups'
import { t_key } from '@helpers/i18n'
import { query_string } from '@helpers/string'
import type { useTranslations } from '@i18n/utils'

type Translate = ReturnType<typeof useTranslations>

export const EMPTY_HANGAR:MyTargetHangar = { lines_by_ship: [], hangars: [] }

/** Where answers to a change land: the alert of a failed one. The pieces themselves swap out of band. */
export const RESULT_ID = 'fleet-ships-result'

export interface FleetShipsView {
    fleet:          FleetUI
    /** Changes the ships and takes pilots off: the FC, strategic FCs, group and campaign managers. */
    can_manage:     boolean
    composition:    FleetCompositionEntry[]
    /** Null when it couldn't be read: the page then has no I'm coming. */
    coming:         FleetComing | null
    targets:        ShipTargetProgress[]
    hangar:         MyTargetHangar
    volunteers:     FleetShipVolunteer[]
    roles:          FleetRoleCoverage | null
    pilots:         SummaryCharacter[]
}

const optional = <T>(what:string, promise:Promise<T>, fallback:T):Promise<T> =>
    promise.catch((error) => {
        console.log(`Skipping ${what}: ${error.message}`)
        return fallback
    })

/** Everything about an upcoming or running fleet's ships. */
export async function fetch_fleet_ships(access_token:string, fleet:FleetUI, can_manage:boolean):Promise<FleetShipsView> {
    const [composition, coming, targets, hangar, volunteers, roles, summary] = await Promise.all([
        get_fleet_composition(access_token, fleet.id),
        optional<FleetComing | null>('coming', get_fleet_coming(access_token, fleet.id), null),
        optional('ship targets', get_fleet_targets(access_token, fleet.id), []),
        optional('hangar', get_my_target_hangar(access_token, fleet.id), EMPTY_HANGAR),
        get_fleet_ship_volunteers(access_token, fleet.id),
        get_fleet_roles(access_token, fleet.id),
        get_characters_summary_sorted(access_token),
    ])
    return { fleet, can_manage, composition, coming, targets, hangar, volunteers, roles, pilots: summary.characters ?? [] }
}

/** The fleet can still be signed up for. */
export const can_sign_up = ({ fleet, coming }:FleetShipsView):boolean =>
    coming !== null && coming.characters.length > 0 && !['cancelled', 'complete'].includes(fleet.status ?? '') && !fleet.tracking?.end_time

/** The viewer runs this fleet: they're there anyway, so there's no I'm coming for them. */
export const is_own_fleet = ({ fleet, pilots }:FleetShipsView):boolean =>
    pilots.some((pilot) => pilot.character_id === fleet.fleet_commander_id)

export interface ShipCount {
    count:      number
    /** What the FC asked for; null when they didn't. */
    target:     number | null
}

export interface RoleShip extends ShipCount {
    entry:      FleetCompositionEntry
    /** The hull, or the fit where the hull is there twice. */
    title:      string
}

export type RoleKey = Exclude<DoctrineGroupKey, 'dread' | 'carrier' | 'fax'>

export interface RoleCard extends ShipCount {
    key:        RoleKey
    title:      string
    /** For a narrow column. */
    short:      string
    ships:      RoleShip[]
}

/** The hull's name, or the fit's where the hull is there twice. */
export function entry_titles(composition:FleetCompositionEntry[]):Map<string, string> {
    const hulls = composition.map(({ ship_id }) => ship_id)
    const twice = (id:number) => hulls.indexOf(id) !== hulls.lastIndexOf(id)
    return new Map(composition.map((entry) => [
        entry.key,
        twice(entry.ship_id) || !entry.ship_name ? short_fit_name(entry.name) : entry.ship_name,
    ]))
}

/** The target line a hull counts toward. The API works out lines by ship class; a hull named in a line needs no lookup. */
function line_finder({ targets, hangar }:FleetShipsView) {
    const by_id = new Map(targets.map((line) => [line.id, line]))
    const by_ship = new Map(hangar.lines_by_ship.map((row) => [row.ship_type_id, by_id.get(row.target_id)]))
    return (ship_id:number):ShipTargetProgress | undefined =>
        by_ship.get(ship_id) ?? targets.find((line) => line.ship_type_ids.includes(ship_id))
}

const sum = (values:number[]) => values.reduce((total, value) => total + value, 0)

/**
 * The doctrine's roles with their ships. A role counts only the ships its FC
 * asked for ("3 of 5"), so a crowd of frigates never hides a missing booster;
 * with nothing asked it counts everyone.
 */
export function role_cards(view:FleetShipsView, t:Translate):RoleCard[] {
    const { composition } = view
    const counts = view.coming?.counts ?? {}
    const titles = entry_titles(listed_once(composition))
    const line_of = line_finder(view)
    const listed = listed_once(composition)
    const hulls_on = (line:ShipTargetProgress) =>
        new Set(listed.filter(({ ship_id }) => line_of(ship_id)?.id === line.id).map(({ ship_id }) => ship_id)).size

    const cards = new Map<RoleKey, RoleCard>()
    for (const group of composition_groups(composition, t)) {
        const capital = ['dread', 'carrier', 'fax', 'capitals'].includes(group.key)
        const key = (capital ? 'capitals' : group.key) as RoleKey
        const card = cards.get(key) ?? {
            key,
            title: capital ? t('doctrine.group_capitals') : group.title,
            short: t(t_key('fleets.bring.short_', key)),
            ships: [],
            count: 0,
            target: null,
        }
        card.ships.push(...group.entries.map((entry) => {
            const line = line_of(entry.ship_id)
            return {
                entry,
                title: titles.get(entry.key) ?? entry.ship_name,
                count: counts[entry.key] ?? 0,
                // "2 of 3" is only true of a ship that fills its line alone.
                target: line && hulls_on(line) === 1 ? line.target : null,
            }
        }))
        cards.set(key, card)
    }

    // A line over several roles counts once, in the first.
    const taken = new Set<number>()
    for (const card of cards.values()) {
        const lines = [...new Map(card.ships.flatMap(({ entry }) => {
            const line = line_of(entry.ship_id)
            return line && !taken.has(line.id) ? [[line.id, line] as const] : []
        })).values()]
        lines.forEach((line) => taken.add(line.id))
        const wanted = new Set(lines.map(({ id }) => id))
        card.target = lines.length > 0 ? sum(lines.map(({ target }) => target)) : null
        card.count = sum(
            (lines.length > 0 ? listed.filter(({ ship_id }) => wanted.has(line_of(ship_id)?.id ?? 0)) : card.ships.map(({ entry }) => entry))
                .map(({ key }) => counts[key] ?? 0),
        )
    }
    return [...cards.values()]
}

/** "3 of 5", or "14" where nothing was asked for. */
export const count_text = ({ count, target }:ShipCount, t:Translate):string =>
    target === null ? String(count) : t('fleets.bring.of').replace('{count}', String(count)).replace('{target}', String(target))

export const volunteer_key = (volunteer:FleetShipVolunteer):string =>
    volunteer.fitting_id ? `f:${volunteer.fitting_id}` :
    volunteer.fleet_fitting_id ? `m:${volunteer.fleet_fitting_id}` :
    `s:${volunteer.ship_id}`

export interface WhoPilot {
    character_id:       number
    character_name:     string
    /** The sign-up, for taking them off; null for a pilot with no ship yet. */
    volunteer_id:       number | null
    /** Named where the row holds more than one ship. */
    ship_name:          string | null
    mine:               boolean
}

export interface WhoRow extends ShipCount {
    title:      string
    ship_id:    number | null
    pilots:     WhoPilot[]
}

export interface WhoIsComing {
    total:      number
    /** The ships the FC asked for, or every ship someone brings when they asked for none. */
    rows:       WhoRow[]
    /** Everyone else. */
    others:     WhoRow[]
}

/** Who is coming in what. Counts are right even where the FC hid the names. */
export function who_is_coming(view:FleetShipsView, t:Translate):WhoIsComing {
    const { targets, volunteers, pilots, coming } = view
    const listed = listed_once(view.composition)
    const ordered = role_cards(view, t).flatMap(({ ships }) => ships)
    const line_of = line_finder(view)
    const mine = new Set(pilots.map(({ character_id }) => character_id))
    const by_key = Map.groupBy(volunteers, volunteer_key)
    const counts = coming?.counts ?? Object.fromEntries([...by_key].map(([key, rows]) => [key, rows.length]))
    const titles = entry_titles(listed)
    const entry_of = new Map(listed.map((entry) => [entry.key, entry]))
    const ship_of = (key:string):number | null =>
        entry_of.get(key)?.ship_id ?? by_key.get(key)?.[0]?.ship_id ?? (key.startsWith('s:') ? Number(key.slice(2)) : null)

    const pilots_in = (keys:string[]):WhoPilot[] => keys
        .flatMap((key) => (by_key.get(key) ?? []).map((volunteer) => ({ key, volunteer })))
        .map(({ key, volunteer }) => ({
            character_id: volunteer.character_id,
            character_name: volunteer.character_name,
            volunteer_id: volunteer.id,
            ship_name: keys.length > 1 ? titles.get(key) ?? volunteer.fitting_name : null,
            mine: mine.has(volunteer.character_id),
        }))
        .sort((a, b) => Number(b.mine) - Number(a.mine) || a.character_name.localeCompare(b.character_name))

    const line_id_of = (key:string) => {
        const ship_id = ship_of(key)
        return ship_id === null ? undefined : line_of(ship_id)?.id
    }
    const keys = Object.keys(counts)
    const row_for = (title:string, ship_id:number | null, row_keys:string[], target:number | null):WhoRow => ({
        title,
        ship_id,
        target,
        count: sum(row_keys.map((key) => counts[key] ?? 0)),
        pilots: pilots_in(row_keys),
    })

    const position = (line:ShipTargetProgress) => {
        const at = ordered.findIndex(({ entry }) => line_of(entry.ship_id)?.id === line.id)
        return at === -1 ? ordered.length : at
    }
    const asked = [...targets].sort((a, b) => position(a) - position(b)).map((line) => {
        const ships = ordered.filter(({ entry }) => line_of(entry.ship_id)?.id === line.id)
        return row_for(
            ships.length === 1 ? ships[0].title : line.name,
            ships[0]?.entry.ship_id ?? line.ship_type_ids[0] ?? null,
            keys.filter((key) => line_id_of(key) === line.id),
            line.target,
        )
    })

    const loose = keys.filter((key) => counts[key] > 0 && line_id_of(key) === undefined)
    const unnamed = loose.filter((key) => !entry_of.has(key) && !by_key.has(key))
    const rest = [
        ...ordered.filter(({ entry }) => loose.includes(entry.key)).map(({ entry, title }) => row_for(title, entry.ship_id, [entry.key], null)),
        ...loose.filter((key) => !entry_of.has(key) && by_key.has(key)).map((key) => {
            const [first] = by_key.get(key)!
            return row_for(first.fitting_name, first.ship_id, [key], null)
        }),
        ...(unnamed.length > 0 ? [row_for(t('fleets.who.other_ships'), null, unnamed, null)] : []),
        ...(coming && coming.waiting_count > 0 ? [{
            title: t('fleets.who.no_ship_yet'),
            ship_id: null,
            target: null,
            count: coming.waiting_count,
            pilots: coming.waiting.map((pilot) => ({ ...pilot, volunteer_id: null, ship_name: null, mine: mine.has(pilot.character_id) })),
        }] : []),
    ]

    return {
        total: sum(Object.values(counts)) + (coming?.waiting_count ?? 0),
        rows: asked.length > 0 ? asked : rest,
        others: asked.length > 0 ? rest : [],
    }
}

/** The viewer's characters that have a ship on this fleet. */
export const my_ships = ({ coming }:FleetShipsView):FleetComingCharacter[] =>
    (coming?.characters ?? []).filter(({ key }) => key)

/** The viewer's ships that the fleet's variant leaves out since it switched: they pick another. */
export function ships_to_repick(view:FleetShipsView):FleetComingCharacter[] {
    const dropped = new Set(view.volunteers.filter(({ pick_again }) => pick_again).map(({ character_id }) => character_id))
    return my_ships(view).filter(({ character_id }) => dropped.has(character_id))
}

/** Whether every one of the viewer's ships is the one of their last fleet on this doctrine. */
export function same_as_last(view:FleetShipsView):boolean {
    const mine = my_ships(view)
    const plan = new Map((view.coming?.plan ?? []).map(({ character_id, key }) => [character_id, key]))
    return Boolean(view.coming?.plan_same_doctrine) && mine.length === plan.size && mine.every(({ character_id, key }) => plan.get(character_id) === key)
}

/** Where a character keeps a hull: the place when it is known, true when only that they own one, null when they don't. */
export function hangar_of({ hangar }:Pick<FleetShipsView, 'hangar'>, character_id:number, ship_id:number | null):string | true | null {
    const row = hangar.hangars.find((owned) => owned.character_id === character_id)
    if (!row || ship_id === null) return null
    const parked = row.parked.find((hull) => hull.ship_type_id === ship_id)
    if (parked) return parked.location_name
    return row.ship_type_ids.includes(ship_id) ? true : null
}

type ModalView = { view:'ship', key:string } | { view:'flying' | 'grid' } | { view:'bring', doctrine_id?:number }

/** The page's own dialogs, one partial. */
export const ships_modal_url = (translatePath:(path:string) => string, { fleet, can_manage }:Pick<FleetShipsView, 'fleet' | 'can_manage'>, view:ModalView):string =>
    `${translatePath('/partials/fleet_ships_modal_component/')}?${query_string({ fleet_id: fleet.id, ...view, ...(can_manage && { can_manage: true }) })}`

/** Attributes that open one of them in the site-wide modal. */
export const opens_modal = (url:string) => ({ 'x-on:click': `show_modal({ partial: ${JSON.stringify(url)} })` })

/** Swap one of them in for the one that is open. */
export const turns_modal = (url:string) => ({
    'hx-get': url,
    'hx-target': '#modal-description',
    'hx-swap': 'innerHTML',
})

/** Attributes of a control that changes the fleet's ships. */
export const ships_action = (translatePath:(path:string) => string, { fleet, can_manage }:Pick<FleetShipsView, 'fleet' | 'can_manage'>, params:Record<string, string | number>) => ({
    'hx-post': `${translatePath('/partials/fleet_ship_volunteers_component/')}?${query_string({ fleet_id: fleet.id, ...params, ...(can_manage && { can_manage: true }) })}`,
    'hx-target': `#${RESULT_ID}`,
    'hx-swap': 'innerHTML',
    'hx-indicator': '.loader',
    'hx-disabled-elt': 'this',
})

/** Only on a save that stored a ship: the partial sends the event (analytics, #3393). */
export const SIGNED_UP = {
    'hx-on:fleet-ships-picked': "window.capture_event && window.capture_event('fleet_signed_up', { fleet_id: event.detail.fleet_id, ships: event.detail.ships })",
}

/** Close the dialog once the change is saved; a failed one keeps it open. */
export const CLOSE_WHEN_SAVED = { 'hx-on:fleet-ships-saved': 'close_modal()' }
