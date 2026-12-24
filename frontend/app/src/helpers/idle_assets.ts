/** What the Assets pages say and link to (docs/idle-assets.md). */
import type { AssetAsk, AssetPilot, AssetStaging, AssetToBring, NeededAssetsContract, NeededItems } from '@dtypes/api.minmatar.org'
import type { ContractField } from '@dtypes/layout_components'
import { eve_day_short } from '@helpers/date'
import { LP_STORE_AMOUNT, format_compact, number_thousand_separator } from '@helpers/numbers'
import { fill } from '@helpers/text'

type Translate = (key: any) => string

export const ASSETS_PATH = '/assets/'
export const ASSETS_COVER = '/images/assets-cover.jpg'
/** Ships to bring and items shown before "more". */
export const SHIPS_SHOWN = 10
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

/** Pilots shown under a row before "more", and ticked to begin with. */
export const PILOTS_SHOWN = 4

/** A number in a row that opens. The `main` one is what a phone shows. */
export interface OpenCell {
    label:      string;
    value:      string;
    main?:      boolean;
    /** After the number on a phone, which has no column names: "held". */
    phone?:     string;
}

export interface OpenRow {
    /** The type its pilots are looked up by. */
    id:         number;
    name:       string;
    /** Under the name on a phone. */
    detail?:    string;
    cells:      OpenCell[];
}

/** A nought is an empty cell, as in the design. */
const units = (value: number): string => value ? number_thousand_separator(value) : ''

export const needed_item_rows = ({ items }: NeededItems, t: Translate): OpenRow[] =>
    items.map((item) => ({
        id: item.type_id,
        name: item.type_name,
        detail: fill(t('assets_page.need_count'), { count: units(item.need) }),
        cells: [
            { label: t('assets_page.col.orders_need'), value: units(item.need) },
            { label: t('assets_page.col.pilots_have'), value: units(item.have), phone: t('assets_page.held'), main: true },
            { label: t('assets_page.col.worth'), value: assets_isk(item.worth) },
        ],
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

/** "Mar 4", or "Mar 4, 2024" in another year. */
export const used_date = (last_used: string, lang: string): string =>
    eve_day_short(lang, last_used, { year: new Date(last_used).getUTCFullYear() !== new Date().getUTCFullYear() })

export const used_text = (last_used: string | null, t: Translate, lang: string): string =>
    last_used ? fill(t('assets_page.last_used'), { date: used_date(last_used, lang) }) : t('assets_page.never_used')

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
