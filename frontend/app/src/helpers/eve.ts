import type { Locales, CharacterRaces } from '@dtypes/layout_components'
import { decode_unicode_escapes } from '@helpers/string'
import { sanitize_eve_html } from '@helpers/safe_html'
import { get_item_id } from '@helpers/sde/items'
import { SHIP_GROUP_NAMES } from '@helpers/ship_groups'

export const get_zkillboard_character_link = (character_id):string => {
    return `https://zkillboard.com/character/${character_id}/`
}

export const get_evewho_character_link = (character_id: number): string => {
    return `https://evewho.com/character/${character_id}`
}

export const get_zkillboard_corporation_link = (corporation_id):string => {
    return `https://zkillboard.com/corporation/${corporation_id}/`
}

export const get_character_faction = (race_id:number, locale:Locales = 'en'):CharacterRaces => {
    const faction_by_race_id = {
        1: 'caldari',
        2: 'minmatar',
        4: 'amarr',
        8: 'gallente'
    }

    return faction_by_race_id[race_id] ?? 'unknown'
}

export const get_race_cover_image = (race:CharacterRaces):string => {
    const covers_by_race = {
        'amarr': 'amarr-cover',
        'minmatar': 'minmatar-cover',
        'caldari': 'caldari-cover',
        'gallente': 'gallente-cover',
    }

    return covers_by_race[race] ?? covers_by_race.caldari
}

export const parse_eve_html = (html:string):string => {
    let stripped_html = html
    
    if (html.length >= 3 && (html.startsWith("u'") && html.endsWith("'")))
        stripped_html = html.slice(2, -1);

    // Any EVE player writes their own bio, and the unicode decoding above
    // turns typed "\u003c" into "<": sanitize before it reaches set:html.
    return sanitize_eve_html(decode_unicode_escapes(stripped_html))
}

const STRUCTURE_TYPE_BY_ID:Record<string, number> = {
    'astrahus': 35832,
    'fortizar': 35833,
    'keepstar': 35834,
    'raitaru': 35825,
    'azbel': 35826,
    'sotiyo': 35827,
    'athanor': 35835,
    'tatara': 35836,
    'tenebrex_cyno_jammer': 37534,
    'pharolux_cyno_beacon': 35840,
    'ansiblex_jump_gate': 35841,
    'orbital_skyhook': 81080,
    'metenox_moon_drill': 81826,
    'mercenary_den': 85230,
    'player_owned_customs_office': 2233,
    'player_owned_starbase': 20059,
}

export const get_structure_id = (structure_type:string):number => STRUCTURE_TYPE_BY_ID[structure_type] ?? null

// Faction variants of a hull ('Draccous' Fortizar) share the hull's structure_type.
const FACTION_HULL_BY_ID:Record<number, number> = {
    47512: 35833, 47513: 35833, 47514: 35833, 47515: 35833, 47516: 35833,
    40340: 35834,
}

/** The structure_type key for an EVE type id (35832 → 'astrahus', 47513 → 'fortizar'), or null. */
export const get_structure_type = (type_id:number):string | null => {
    const hull_id = FACTION_HULL_BY_ID[type_id] ?? type_id
    return Object.entries(STRUCTURE_TYPE_BY_ID).find(([, id]) => id === hull_id)?.[0] ?? null
}

export const SHIP_TYPES_SORTED = SHIP_GROUP_NAMES

export const sec_status_class = (security:string):string => {
    const SEC_CLASS = {
        '1.0': 'text-status-1',
        '0.9': 'text-status-point-9',
        '0.8': 'text-status-point-8',
        '0.7': 'text-status-point-7',
        '0.6': 'text-status-point-6',
        '0.5': 'text-status-point-5',
        '0.4': 'text-status-point-4',
        '0.3': 'text-status-point-3',
        '0.2': 'text-status-point-2',
        '0.1': 'text-status-point-1',
        '0': 'text-status-null',
    }

    return SEC_CLASS[security] ?? 'text-status-null'
}

import { useTranslations } from '@i18n/utils';

const t = useTranslations('en')

export const structure_type_with_translations = [ 'player_owned_customs_office', 'mercenary_den', 'player_owned_starbase' ] as const
export type StructureTypeWithTranslation = typeof structure_type_with_translations[number]

export const get_selected_item_translation = (system:string, planet: string, timer:Date) => {
    return `${system} - ${t('planet')} ${planet}\r\n`+
            `0 km\r\n`+
            `Reinforced until ${format_selected_item_date(timer)}`
}

function format_selected_item_date(date:Date) {
    const pad = num => String(num).padStart(2, '0')
    const year = date.getFullYear()
    const month = pad(date.getMonth() + 1)
    const day = pad(date.getDate())
    const hours = pad(date.getHours())
    const minutes = pad(date.getMinutes())
    const seconds = pad(date.getSeconds())

    return `${year}.${month}.${day} ${hours}:${minutes}:${seconds}`
}

