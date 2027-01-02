import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import { i18n } from '@helpers/i18n'
import {
    AUDIENCES,
    PURPOSES,
    RECORD_KINDS,
    STANDINGS,
    RULES,
    decided_line,
    AGREEMENT_AUDIENCES,
    by_groups,
    default_audience,
    LIST_SECTIONS,
    group_lines,
    is_spaced_out,
    other_groups,
    parse_group_kind,
    parse_group_ref,
    agreement_with,
    group_names,
    same_promises,
    saved_on,
    standing_logo,
    PROMISE_TARGETS,
    promise_lines,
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
import type { IntelPromises } from '@dtypes/api.minmatar.org'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const { t } = i18n(new URL('https://my.minmatar.org/'))
const promises = (fields: object = {}): IntelPromises => ({ no_shooting: [], regions: [], no_warmongering: false, ...fields })
const staged = (...stagings: string[]) => ({ stagings })

describe('intel standings key families', () => {
    it('cover every value the pages build a key from', () => {
        const keys = [
            ...STANDINGS.flatMap((value) => [`heading.${value}`, `standing.${value}`]),
            ...RECORD_KINDS.map((value) => `kind.${value}`),
            ...AUDIENCES.map((value) => `audience.${value}`),
            ...AGREEMENT_AUDIENCES.map((value) => `agreement_audience.${value}`),
            ...PROMISE_TARGETS.map(({ id }) => `target.${id}`),
            ...['we', 'they'].flatMap((side) => [side, `dont_shoot.${side}`, `dont_shoot_all.${side}`, `stay_out.${side}`]),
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
        const group = { kind: 'alliance' as const, id: 1, name: 'Quiet Orbit', standing: 'developing' as const, we_promised: promises(), stagings: ['Tama'], structures: 1, alliances: [], alliance_count: 0, logo_id: null }
        const lines = (fields: object) => group_lines({ ...group, talking_about: '', ...fields }, t, 'en')
        expect(lines({})).toEqual(['Stages in Tama', '1 structure'])
        expect(lines({ talking_about: 'fees, $& and docking' })).toEqual(['Talking about fees, $& and docking', '1 structure'])
        const we_promised = promises({ no_shooting: ['everything'] })
        expect(lines({ we_promised })).toEqual(['Don\'t shoot anything', '1 structure'])
        expect(lines({ we_promised, talking_about: 'docking' })).toEqual(['Talking about docking', 'Don\'t shoot anything', '1 structure'])
    })

    it('say what we have to keep to, one line for each kind', () => {
        const lines = (fields: object) => promise_lines(promises(fields), t, 'en')
        expect(lines({})).toEqual([])
        expect(lines({ no_warmongering: true })).toEqual(['No warmongering'])
        expect(lines({ no_shooting: ['l_structures', 'xl_structures'] })).toEqual(['Don\'t shoot XL and L structures'])
        expect(lines({ no_shooting: ['xl_structures', 'm_structures', 'drills'] })).toEqual(['Don\'t shoot XL and M structures and drills'])
        expect(lines({ no_shooting: ['xl_structures', 'l_structures', 'm_structures', 'drills'] })).toEqual(['Don\'t shoot structures and drills'])
        expect(lines({ no_shooting: ['xl_structures', 'pocos'] })).toEqual(['Don\'t shoot XL structures and POCOs'])
        expect(lines({ no_shooting: ['miners'], regions: [{ id: 1, name: 'Northlight' }, { id: 2, name: 'Eastmark' }] }))
            .toEqual(['Don\'t shoot miners', 'Stay out of fights in Northlight and Eastmark'])
    })

    it('count structures, and say nothing for none', () => {
        expect([0, 1, 12].map((count) => structures_line(count, t))).toEqual(['', '1 structure', '12 structures'])
    })
})

describe('a coalition', () => {
    it('has the logo of its first alliance', () => {
        expect(standing_logo({ kind: 'coalition', id: 9, logo_id: 99000001 }, 64)).toContain('/alliances/99000001/')
        expect(standing_logo({ kind: 'corporation', id: 98000001, logo_id: null })).toContain('/corporations/98000001/')
    })

    it('says which of its alliances something was saved on', () => {
        const league = { kind: 'coalition' as const, name: 'The League' }
        expect(saved_on({ about: 'Two' }, league)).toBe('Two')
        expect(saved_on({ about: 'The League' }, league)).toBe('')
        expect(saved_on({ about: 'The League' }, { kind: 'alliance', name: 'Two' })).toBe('')
    })

    it('is a group in an address and in a form', () => {
        expect([parse_group_kind('coalition'), parse_group_kind('alliance'), parse_group_kind('character')]).toEqual(['coalition', 'alliance', null])
        expect(parse_group_ref('coalition:9')).toEqual({ kind: 'coalition', id: 9 })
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

    it('say how long they hold', () => {
        expect(until_line(null, t, 'en')).toBe('No end date')
        expect(until_line('2027-01-03', t, 'en')).toBe('Until 3 Jan 2027')
        expect(until_line('2026-12-31', t, 'en')).toBe('Until 31 Dec')
    })

    it('are the coalition\'s on the page of an alliance in it, and never name that alliance', () => {
        const league = { kind: 'coalition' as const, id: 9, name: 'The League', logo_id: 1 }
        const page = { kind: 'alliance' as const, id: 2, name: 'Two', logo_id: null, coalition: league }
        const other = { kind: 'alliance' as const, id: 3, name: 'Three', logo_id: null }
        expect(agreement_with({ groups: [other, league] }, page)).toEqual({ from: league, groups: [league, other] })
        // One of its own, from before it joined.
        expect(agreement_with({ groups: [page, other] }, page)).toEqual({ from: null, groups: [page, other] })
        expect(agreement_with({ groups: [other, page] }, { ...page, coalition: null }).from).toBeNull()
    })

    it('name one or two groups, and count the rest', () => {
        const names = (...all: string[]) => group_names(all.map((name) => ({ name })), t, 'en')
        expect(names('A')).toBe('A')
        expect(names('A', 'B')).toBe('A and B')
        expect(names('$& A', 'B', 'C')).toBe('$& A and 2 more')
    })

    it('are one line on a phone only when both promised exactly the same', () => {
        const same = (we: object, they: object) => same_promises({ we_promised: promises(we), they_promised: promises(they) })
        const [north, east] = [{ id: 1, name: 'Northlight' }, { id: 2, name: 'Eastmark' }]
        expect(same({ no_shooting: ['drills', 'pocos'], regions: [north, east] }, { no_shooting: ['pocos', 'drills'], regions: [east, north] })).toBe(true)
        expect(same({ regions: [north] }, { regions: [east] })).toBe(false)
        expect(same({ no_warmongering: true }, {})).toBe(false)
    })

    it('share a heading when they are with the same groups, in any order', () => {
        const [a, b] = [{ kind: 'alliance' as const, id: 1, name: 'A', logo_id: null }, { kind: 'corporation' as const, id: 1, name: 'B', logo_id: null }]
        const rows = [{ id: 1, groups: [a, b] }, { id: 2, groups: [a] }, { id: 3, groups: [b, a] }]
        expect(by_groups(rows).map((some) => some.map((row) => row.id))).toEqual([[1, 3], [2]])
    })

    it('reads groups from the form and leaves out the one whose page it is', () => {
        expect(parse_group_ref('alliance:99000001')).toEqual({ kind: 'alliance', id: 99000001 })
        expect([parse_group_ref('character:1'), parse_group_ref('alliance:x'), parse_group_ref('')]).toEqual([null, null, null])
        const groups = [{ kind: 'alliance' as const, id: 1, name: 'A', logo_id: null }, { kind: 'corporation' as const, id: 1, name: 'B', logo_id: null }]
        expect(other_groups({ groups }, { kind: 'alliance', id: 1 })).toEqual([groups[1]])
    })

    it('sends no answer about blue in EVE when none was given', () => {
        const form = new FormData()
        expect(read_record_form(form)).toMatchObject({ blue: null, until: null })
        form.set('blue', 'no')
        form.set('until', '2026-12-27')
        expect(read_record_form(form)).toMatchObject({ blue: false, until: '2026-12-27' })
    })

    it('reads each side\'s own ticks, and only terms there are', () => {
        const form = new FormData()
        for (const term of ['drills', 'xl_structures', 'no_warmongering', 'titans']) form.append('we', term)
        form.append('they_regions', '10000042')
        form.append('they_regions', 'x')
        expect(read_record_form(form)).toMatchObject({
            we_promised: { no_shooting: ['xl_structures', 'drills'], region_ids: [], no_warmongering: true },
            they_promised: { no_shooting: [], region_ids: [10000042], no_warmongering: false },
        })
    })

    it('never opens an agreement up when nobody picked who sees it', () => {
        const form = new FormData()
        expect(AGREEMENT_AUDIENCES).not.toContain(read_record_form(form).audience)
        form.set('audience', 'leaders')
        expect(read_record_form(form).audience).toBe('leaders')
    })
})
