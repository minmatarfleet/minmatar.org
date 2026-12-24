/** What the Assets pages say and link to (docs/idle-assets.md). */
import type { AssetHangar, AssetToBring, NeededAssetsContract } from '@dtypes/api.minmatar.org'
import type { ContractField } from '@dtypes/layout_components'
import { LP_STORE_AMOUNT, format_compact, number_thousand_separator } from '@helpers/numbers'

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

/** An item exchange's fields, in the order the EVE client asks for them. */
export function needed_contract_fields(contract: NeededAssetsContract, t: Translate): ContractField[] {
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
