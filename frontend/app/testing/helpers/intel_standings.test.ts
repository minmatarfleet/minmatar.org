import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import { i18n } from '@helpers/i18n'
import {
    AGREEMENTS,
    AUDIENCES,
    agreements_line,
    PURPOSES,
    RECORD_KINDS,
    STANDINGS,
    RULES,
    decided_line,
    default_audience,
    LIST_SECTIONS,
    group_lines,
    is_spaced_out,
    other_groups,
    parse_group_ref,
    parse_record_kind,
    parse_standing,
    parse_verdict,
    read_record_form,
    recommendation_picture,
    recommendation_place,
    recommendation_title,
    recommendation_why,
    relation_label,
    ships_line,
    ships_text,
    staging_line,
    structure_place,
    structure_state,
    structures_line,
    until_line,
    why_line,
} from '@helpers/intel_standings'
import { ui } from '@i18n/ui'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const { t } = i18n(new URL('https://my.minmatar.org/'))
const staged = (...stagings: string[]) => ({ stagings })

describe('intel standings key families', () => {
    it('cover every value the pages build a key from', () => {
        const keys = [
            ...STANDINGS.flatMap((value) => [`heading.${value}`, `standing.${value}`]),
            ...RECORD_KINDS.map((value) => `kind.${value}`),
            ...AUDIENCES.map((value) => `audience.${value}`),
            ...['staging', 'ship_cache'].map((value) => `add_kind.${value}`),
            ...['alliance', 'corporation'].map((value) => `group_kind.${value}`),
            ...PURPOSES.map((value) => `purpose.${value}`),
            ...['main', 'pet', 'alt', 'ally', 'associate', 'member'].map((value) => `relation.${value}`),
            // EveStructure conditions, then EveStructureTimer states.
            ...['reinforced', 'low_power', 'abandoned'].map((value) => `state.${value}`),
            ...RULES.flatMap((rule) => [`recommendations.rule.${rule.id}`, `recommendations.means.${rule.id}`]),
            ...['drill_lost', 'drill_lost_more', 'drill_destroyed', 'skyhook_lost', 'skyhook_lost_more', 'offices_destroyed', 'offices_destroyed_more', 'deaths', 'new_ship', 'timer_owner', 'timer_defended', 'scan', 'holds']
                .map((value) => `recommendations.why.${value}`),
            ...['anchoring', 'armor', 'hull', 'unanchoring'].map((value) => `timer.${value}`),
        ]
        expect(keys.filter((key) => !(`intel.standings.${key}` in ui.en))).toEqual([])
    })
})

describe('the lines on a group card', () => {
    it('name up to two stagings and count the rest', () => {
        expect(staging_line(staged('Huola'), t)).toBe('Stages in Huola')
        expect(staging_line(staged('Huola', 'Lamaa'), t)).toBe('Stages in Huola and Lamaa')
        expect(staging_line(staged('Huola', 'Lamaa', 'Tama', 'Auga'), t)).toBe('Stages in Huola, Lamaa and 2 more')
    })

    it('say nothing of a staging nobody saved', () => {
        expect(staging_line(staged(), t)).toBe('')
    })

    it('keep a name set apart letter by letter on one line', () => {
        expect(['T A L L O W', 'Tallow', 'A Tallow', 'X Y'].map(is_spaced_out)).toEqual([true, false, false, false])
    })

    it('list the groups without a standing last', () => {
        expect(LIST_SECTIONS).toEqual([...STANDINGS, null])
    })

    it('lead with what we talk about, and leave out where they stage', () => {
        const group = { kind: 'alliance' as const, id: 1, name: 'Quiet Orbit', standing: 'developing' as const, agreements: [], stagings: ['Tama'], structures: 1 }
        const lines = (fields: object) => group_lines({ ...group, talking_about: '', ...fields }, t, 'en')
        expect(lines({})).toEqual(['Stages in Tama', '1 structure'])
        expect(lines({ talking_about: 'fees, $& and docking' })).toEqual(['Talking about fees, $& and docking', '1 structure'])
        const agreements = [{ agreement: 'non_aggression' as const, until: null }]
        expect(lines({ agreements })).toEqual(['Non-aggression pact', '1 structure'])
        expect(lines({ agreements, talking_about: 'docking' })).toEqual(['Talking about docking', 'Non-aggression pact', '1 structure'])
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
        expect(structure_state({ state: 'armor', timer: '2026-12-26T18:45:00Z' }, t, 'en')).toBe('Armor timer, Sat 26 Dec, 18:45 EVE')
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
        expect([parse_record_kind('note'), parse_record_kind('treaty')]).toEqual(['note', null])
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

describe('recommendations', () => {
    const proof = (at: string) => ({ at, type_id: 1, type_name: '', place: '', killmail_id: 1, other_kind: '', other_id: null, other_name: '' })
    const row = { kind: 'structure' as const, type_id: 2233, type_name: 'Customs Office', system_name: 'Huola', places: ['I', 'II'], count: 2, pilots: 0, days: 0, name: '', who: '', proof: [] }
    const why = (fields: object) => recommendation_why({ reason: 'holds', ...row, ...fields }, t, 'en')

    it('say why in one sentence, oldest day first', () => {
        expect(why({ reason: 'drill_lost', count: 1, proof: [proof('2026-11-28T10:00:00Z'), proof('2026-10-03T10:00:00Z')] })).toBe('They lost drills here Sat 3 Oct and Sat 28 Nov.')
        expect(why({ reason: 'drill_lost', count: 1, proof: [proof('2026-11-28T10:00:00Z')] })).toBe('They lost a drill here Sat 28 Nov.')
        expect(why({ reason: 'offices_destroyed', proof: [proof('2026-12-09T10:00:00Z'), proof('2026-12-09T09:00:00Z')] })).toBe('They destroyed all 2 on Wed 9 Dec.')
        expect(why({ reason: 'deaths', pilots: 19, days: 14 })).toBe('19 of their pilots died here on 14 different days.')
        expect(why({ reason: 'scan', name: 'Room $& ~COUNT', proof: [proof('2026-12-12T10:00:00Z')] })).toBe('“Room $& ~COUNT” on a D-scan someone shared Sat 12 Dec.')
    })

    it('are named by what they are', () => {
        expect(recommendation_title(row, t)).toBe('2 customs offices')
        expect(recommendation_title({ ...row, count: 1 }, t)).toBe('Customs Office')
        expect(recommendation_title({ ...row, kind: 'staging' }, t)).toBe('Staging')
        expect(recommendation_place(row)).toBe('I, II')
        expect(recommendation_picture(row)).toBe(2233)
        expect(recommendation_picture({ kind: 'ship_cache', type_id: null })).toBe(24692)
        expect(recommendation_picture({ kind: 'staging', type_id: null })).toBe(35833)
    })

    it('say where a decision put them', () => {
        expect(decided_line({ ...row, verdict: 'confirmed' }, t)).toBe('2 customs offices in Huola added to Structures')
        expect(decided_line({ ...row, kind: 'staging', verdict: 'confirmed' }, t)).toBe('Staging in Huola added to Overview')
        expect(decided_line({ ...row, count: 1, verdict: 'rejected' }, t)).toBe('Not theirs: Customs Office in Huola')
        expect(parse_verdict('confirmed')).toBe('confirmed')
        expect(parse_verdict('maybe')).toBeFalsy()
    })
})

describe('agreements', () => {
    beforeEach(() => { vi.useFakeTimers({ now: new Date('2026-12-24T02:00:00Z') }) })
    afterEach(() => { vi.useRealTimers() })

    it('are the line on the card, with the last day of each', () => {
        expect(agreements_line([], t, 'en')).toBe('')
        expect(agreements_line([
            { agreement: 'non_aggression', until: '2026-12-27' },
            { agreement: 'non_interference', until: null },
            { agreement: 'other', until: null },
        ], t, 'en')).toBe('Non-aggression pact until Sun 27 Dec, Non-interference, Agreement')
        expect(until_line(null, t, 'en')).toBe('No end date')
        expect(until_line('2027-01-03', t, 'en')).toBe('Until 3 Jan 2027')
    })

    it('names and explains every kind', () => {
        for (const kind of AGREEMENTS) {
            expect(ui.en).toHaveProperty([`intel.standings.agreement.${kind}`])
            expect(ui.en).toHaveProperty([`intel.standings.end_consequence.${kind}`])
        }
    })

    it('reads groups from the form and leaves out the one whose page it is', () => {
        expect(parse_group_ref('alliance:99000001')).toEqual({ kind: 'alliance', id: 99000001 })
        expect([parse_group_ref('character:1'), parse_group_ref('alliance:x'), parse_group_ref('')]).toEqual([null, null, null])
        const groups = [{ kind: 'alliance' as const, id: 1, name: 'A' }, { kind: 'corporation' as const, id: 1, name: 'B' }]
        expect(other_groups({ groups }, { kind: 'alliance', id: 1 })).toEqual([groups[1]])
    })

    it('sends no answer about blue in EVE when none was given', () => {
        const form = new FormData()
        expect(read_record_form(form)).toMatchObject({ blue: null, until: null, agreement: null })
        form.set('blue', 'no')
        form.set('until', '2026-12-27')
        form.set('agreement', 'other')
        expect(read_record_form(form)).toMatchObject({ blue: false, until: '2026-12-27', agreement: 'other' })
    })
})
