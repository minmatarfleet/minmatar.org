/** What the Assets pages say and link to (docs/idle-assets.md). */
import type { AssetAsk, AssetHangar, AssetPilot, AssetStaging, AssetToBring, FarDoctrineShips, IdleCapitals, NeededAssetsContract, NeededItems } from '@dtypes/api.minmatar.org'
import type { ContractField } from '@dtypes/layout_components'
import { eve_day_short } from '@helpers/date'
import { LP_STORE_AMOUNT, format_compact, number_thousand_separator } from '@helpers/numbers'
import { fill } from '@helpers/text'

type Translate = (key: any) => string

export const ASSETS_PATH = '/assets/'
export const ASSETS_COVER = '/images/assets-cover.jpg'
/** Cards and places shown before "more". */
export const SHIP_CARDS_SHOWN = 4
export const PLACES_SHOWN = 8

export const assets_isk = (value: number): string => format_compact(value, LP_STORE_AMOUNT)

/** "Typhoon", "2 Typhoons", "2 Moros", "2 Phoenixes". */
export function count_ships(name: string, count: number): string {
    if (count === 1) return name
    const plural = /s$/i.test(name) ? name : /(x|ch|sh)$/i.test(name) ? `${name}es` : `${name}s`
    return `${number_thousand_separator(count)} ${plural}`
}

/** The jump planner for a capital, the freight calculator for the rest, filled in. */
export function move_path(ship: AssetToBring): string {
    if (ship.is_capital) {
        const params = new URLSearchParams({
            ship: String(ship.type_id),
            pilot: String(ship.character_id),
            from: String(ship.from_system_id),
            ...(ship.to_system_id ? { to: String(ship.to_system_id) } : {}),
        })
        return `/universe/jump-planner/?${params}`
    }
    return `/market/freight/calculator/?${new URLSearchParams({
        to: String(ship.to_location_id),
        m3: String(ship.m3),
        collateral: String(ship.worth),
    })}`
}

export interface HangarRow extends AssetHangar {
    /** The system, or what we call a structure we can't read. */
    name:       string;
    /** Under the name: asset safety, or the station where the name alone could be two rows. */
    detail:     string;
    /** Another row has the same name, so a phone shows the station too. */
    twice:      boolean;
    /** What the search looks in. */
    search:     string;
}

/** Rows for the table. `stations` always names the station; otherwise only where two rows would read the same. */
export function hangar_rows(hangars: AssetHangar[], t: Translate, stations: boolean): HangarRow[] {
    const names = hangars.map(({ place }) => place.system_name ?? t('assets_page.unknown_place'))
    return hangars.map((hangar, index) => {
        const name = names[index]
        const twice = names.filter((other) => other === name).length > 1
        const station = (stations || twice) && hangar.place.station !== name ? hangar.place.station ?? '' : ''
        return {
            ...hangar,
            name,
            twice,
            detail: hangar.in_asset_safety ? t('assets_page.in_safety') : station,
            search: [name, hangar.place.station ?? '', ...hangar.kinds.map((kind) => kind.type_name)].join(' ').toLowerCase(),
        }
    })
}

type ItemExchange = Pick<NeededAssetsContract, 'buyer_id' | 'buyer_name' | 'station' | 'isk' | 'items'>

/** An item exchange's fields, in the order the EVE client asks for them. */
export function needed_contract_fields(contract: ItemExchange, t: Translate): ContractField[] {
    const isk = number_thousand_separator(contract.isk)
    return [
        { key: 'type', label: t('assets_page.contract.type'), value: t('assets_page.contract.type_value') },
        { key: 'private_to', label: t('assets_page.contract.private_to'), value: contract.buyer_name, copy: contract.buyer_name, character_id: contract.buyer_id },
        { key: 'station', label: t('assets_page.contract.station'), value: contract.station, copy: contract.station },
        {
            key: 'items',
            label: t('assets_page.contract.items'),
            value: contract.items.map((item) => `${number_thousand_separator(item.count)} ${item.type_name}`).join(', '),
        },
        { key: 'isk', label: t('assets_page.contract.isk'), value: isk, copy: String(contract.isk) },
        { key: 'expires', label: t('assets_page.contract.expires'), value: t('assets_page.contract.two_weeks') },
    ]
}

/** What the Corporation and Alliance tabs show, by the address's `view`. */
export const ASSET_VIEWS = ['capitals', 'doctrine-ships', 'items'] as const
export type AssetsView = typeof ASSET_VIEWS[number]
export const asset_view = (value: string | null): AssetsView => ASSET_VIEWS.find((view) => view === value) ?? 'capitals'

/** Pilots shown under a row before "more", and ticked to begin with. */
export const PILOTS_SHOWN = 4

/** A number in a row that opens. The `main` one is what a phone shows. */
export interface OpenCell {
    label:      string;
    value:      string;
    main?:      boolean;
    /** After the number: "of 100". */
    rest?:      string;
    /** After the number on a phone, which has no column names: "held". */
    phone?:     string;
}

export interface OpenRow {
    /** What the row's pilots are looked up by: a place, or a type. */
    id:         number;
    name:       string;
    type_id?:   number;
    /** Under the name on a phone. */
    detail?:    string;
    cells:      OpenCell[];
    /** Whether anybody is behind it. */
    opens:      boolean;
}

/** A nought is an empty cell, as in the design. */
const units = (value: number): string => value ? number_thousand_separator(value) : ''

export const capital_rows = ({ places, sees_supers }: IdleCapitals, t: Translate): OpenRow[] =>
    places.map((row) => ({
        id: row.place.location_id,
        name: row.place.system_name ?? t('assets_page.unknown_place'),
        cells: [
            { label: t('assets_page.col.dreadnoughts'), value: units(row.dreadnoughts) },
            { label: t('assets_page.col.carriers'), value: units(row.carriers) },
            { label: t('assets_page.col.force_auxiliaries'), value: units(row.force_auxiliaries) },
            ...(sees_supers ? [{ label: t('assets_page.col.supers'), value: units(row.supers) }] : []),
            {
                label: t('assets_page.col.idle'),
                value: number_thousand_separator(row.idle),
                rest: fill(t('assets_page.of_total'), { total: number_thousand_separator(row.total) }),
                main: true,
            },
        ],
        opens: row.idle > 0,
    }))

export const doctrine_ship_rows = ({ ships, stagings }: FarDoctrineShips, t: Translate): OpenRow[] =>
    ships.map((ship) => ({
        id: ship.type_id,
        type_id: ship.type_id,
        name: ship.type_name,
        cells: [
            ...stagings.map((staging, index) => ({ label: staging.name, value: units(ship.at[index]) })),
            { label: t('assets_page.col.elsewhere'), value: units(ship.elsewhere), main: true },
        ],
        opens: true,
    }))

export const needed_item_rows = ({ items }: NeededItems, t: Translate): OpenRow[] =>
    items.map((item) => ({
        id: item.type_id,
        type_id: item.type_id,
        name: item.type_name,
        detail: fill(t('assets_page.need_count'), { count: units(item.need) }),
        cells: [
            { label: t('assets_page.col.orders_need'), value: units(item.need) },
            { label: t('assets_page.col.pilots_have'), value: units(item.have), phone: t('assets_page.held'), main: true },
            { label: t('assets_page.col.worth'), value: assets_isk(item.worth) },
        ],
        opens: true,
    }))

/** What an ask sends back for a pilot's pile, and reads again. */
export const pile_key = (pilot: AssetPilot): string => [pilot.user_id, pilot.type_id, pilot.location_id].join(':')

export function read_pile_key(value: string): { user_id: number; type_id: number; location_id: number } | null {
    const parts = value.split(':').map(Number)
    if (parts.length !== 3 || !parts.every((part) => Number.isSafeInteger(part) && part > 0)) return null
    const [user_id, type_id, location_id] = parts
    return { user_id, type_id, location_id }
}

/** The first few pilots, until one has been asked: from then on, whoever sends picks. Items stop at what our orders need. */
export function ticked_pilots(pilots: AssetPilot[], need?: number, to?: string): string[] {
    if (pilots.some(({ answer }) => answer !== null)) return []
    let left = need ?? Infinity
    const ticked: string[] = []
    for (const pilot of pilots.slice(0, PILOTS_SHOWN)) {
        if (left <= 0) break
        // Already there.
        if (to && pilot.system_name === to) continue
        left -= pilot.count
        ticked.push(pile_key(pilot))
    }
    return ticked
}

/** "Moving them", "Asked", or nothing when nobody asked. */
export function answer_text({ answer, count }: AssetPilot, t: Translate): string {
    if (answer === null) return ''
    return t(answer === '' ? 'assets_page.answer.asked' : `assets_page.answer.${answer}${count === 1 ? '' : '_many'}`)
}

export const flown_text = ({ last_flown }: AssetPilot, t: Translate, lang: string): string =>
    last_flown ? fill(t('assets_page.flown'), { date: eve_day_short(lang, last_flown) }) : t('assets_page.never_flown')

/** Where these ships can go: not the system they all are in already, whichever station it is. */
export const ask_stagings = (stagings: AssetStaging[], pilots: AssetPilot[]): AssetStaging[] =>
    stagings.filter(({ name }) => pilots.some(({ system_name }) => system_name !== name))

/** What a pilot is asked, and the answers they have. */
export function ask_words(ask: AssetAsk, t: Translate) {
    const many = ask.count === 1 ? '' : '_many'
    const what = ask.kind === 'ship' ? count_ships(ask.type_name, ask.count) : `${number_thousand_separator(ask.count)} ${ask.type_name}`
    return {
        title: ask.kind === 'ship'
            ? fill(t('assets_page.can_you_bring'), { what, place: ask.to_system ?? t('assets_page.staging') })
            : fill(t('assets_page.can_you_sell'), { what }),
        answers: [
            ...(ask.kind === 'ship' ? [{ value: 'moving', label: t(`assets_page.i_move${many}`) }] : []),
            { value: 'selling', label: t(`assets_page.i_sell${many}`) },
            { value: 'keeping', label: ask.from_system ? fill(t(`assets_page.i_keep_in${many}`), { place: ask.from_system }) : t(`assets_page.i_keep${many}`) },
        ],
    }
}
