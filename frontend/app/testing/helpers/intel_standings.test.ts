import { describe, expect, it } from 'vitest'

import { i18n } from '@helpers/i18n'
import {
    AUDIENCES,
    PURPOSES,
    RECORD_KINDS,
    STANDINGS,
    default_audience,
    parse_record_kind,
    parse_standing,
    read_record_form,
    relation_label,
    ships_line,
    ships_text,
    staging_line,
    structure_place,
    structure_state,
    structures_line,
    why_line,
} from '@helpers/intel_standings'
import { ui } from '@i18n/ui'

const { t } = i18n(new URL('https://my.minmatar.org/'))
const enemy = (...stagings: string[]) => ({ standing: 'enemy' as const, stagings })

describe('intel standings key families', () => {
    it('cover every value the pages build a key from', () => {
        const keys = [
            ...STANDINGS.flatMap((value) => [`heading.${value}`, `standing.${value}`]),
            ...RECORD_KINDS.map((value) => `kind.${value}`),
            ...AUDIENCES.map((value) => `audience.${value}`),
            ...PURPOSES.map((value) => `purpose.${value}`),
            ...['main', 'pet', 'alt', 'ally', 'associate', 'member'].map((value) => `relation.${value}`),
            // EveStructure conditions, then EveStructureTimer states.
            ...['reinforced', 'low_power', 'abandoned'].map((value) => `state.${value}`),
            ...['anchoring', 'armor', 'hull', 'unanchoring'].map((value) => `timer.${value}`),
        ]
        expect(keys.filter((key) => !(`intel.standings.${key}` in ui.en))).toEqual([])
    })
})

describe('the lines on a group card', () => {
    it('name up to two stagings and count the rest', () => {
        expect(staging_line(enemy('Huola'), true, t)).toBe('Stages in Huola')
        expect(staging_line(enemy('Huola', 'Lamaa'), true, t)).toBe('Stages in Huola and Lamaa')
        expect(staging_line(enemy('Huola', 'Lamaa', 'Tama', 'Auga'), true, t)).toBe('Stages in Huola, Lamaa and 2 more')
    })

    it('say a staging is not known only for enemies, and only to pilots who would see it', () => {
        expect(staging_line(enemy(), true, t)).toBe('Staging not known')
        expect(staging_line(enemy(), false, t)).toBe('')
        expect(staging_line({ standing: 'friend', stagings: [] }, true, t)).toBe('')
    })

    it('count structures, and say nothing for none', () => {
        expect([0, 1, 12].map((count) => structures_line(count, t))).toEqual(['', '1 structure', '12 structures'])
    })
})

describe('ships', () => {
    const ships = [
        { type_id: 1, name: 'Revelation', count: 3 },
        { type_id: 2, name: 'Abaddon', count: 40 },
        { type_id: 3, name: 'Damnation', count: 12 },
        { type_id: 4, name: 'Loki', count: 5 },
    ]

    it('show the first two and count the hulls behind them', () => {
        expect(ships_line(ships.slice(0, 2), t)).toBe('3 Revelation, 40 Abaddon')
        expect(ships_line(ships, t)).toBe('3 Revelation, 40 Abaddon and 17 more')
    })

    it('go back to the text they are typed in', () => {
        expect(ships_text(ships.slice(0, 2))).toBe('3 Revelation\n40 Abaddon')
    })
})

describe('who flies with whom', () => {
    it('is a guess until someone confirms it', () => {
        expect(relation_label({ relation: 'pet', likely: true }, t)).toBe('Likely pet')
        expect(relation_label({ relation: 'pet', likely: false }, t)).toBe('Pet')
    })

    it('says why, and nothing for a row added by hand', () => {
        expect(why_line({ share: 0.58, since: '2026-10-01' }, t, 'en')).toMatch(/^On 58% of the same kills since Oct/)
        expect(why_line({ share: 0.58, since: null }, t, 'en')).toBe('On 58% of the same kills')
        expect(why_line({ share: null, since: '2026-10-01' }, t, 'en')).toBe('')
    })
})

describe('structures', () => {
    it('show the next timer in EVE time, else the condition', () => {
        expect(structure_state({ state: 'armor', timer: '2026-12-26T18:45:00Z' }, t, 'en')).toBe('Armor timer, Dec 26 18:45')
        expect(structure_state({ state: 'low_power', timer: null }, t, 'en')).toBe('Low power')
        expect(structure_state({ state: '', timer: null }, t, 'en')).toBe('')
    })

    it('drop the system from the name, which has its own line', () => {
        expect(structure_place({ place: 'Huola - Lamp Room', system_name: 'Huola' })).toBe('Lamp Room')
        expect(structure_place({ place: 'VII, moon 4', system_name: 'Huola' })).toBe('VII, moon 4')
    })
})

describe('the record form', () => {
    it('refuses values no choice has', () => {
        expect([parse_standing('enemy'), parse_standing('ally'), parse_standing(null)]).toEqual(['enemy', null, null])
        expect([parse_record_kind('note'), parse_record_kind('agreement')]).toEqual(['note', null])
    })

    it('hides a record with an unknown audience rather than showing it to everyone', () => {
        const form = new FormData()
        form.set('audience', 'everybody')
        form.set('system_id', '30003067')
        form.set('purpose', 'main')
        expect(read_record_form(form)).toMatchObject({ audience: 'fleet_commanders', system_id: 30003067, purpose: 'main', type_id: null })
    })

    it('starts closed for contacts and enemy stagings, open for structures and where friends stage', () => {
        expect(default_audience('contact', 'friend')).toBe('diplomats')
        expect(default_audience('staging', 'enemy')).toBe('fleet_commanders')
        expect(default_audience('staging', 'friend')).toBe('alliance')
        expect(default_audience('structure', 'enemy')).toBe('alliance')
        expect(default_audience('note', 'friend')).toBe('fleet_commanders')
    })
})
