import { afterEach, describe, expect, it, vi } from 'vitest'

import { ui } from '@i18n/ui'
import type { QuizMatch } from '@dtypes/api.minmatar.org'
import { link_code, QUIZ_TIMES, quiz_answers, quiz_hours_text, quiz_lines, quiz_other_text, with_link_code } from '@helpers/corporations/quiz'
import type { QuizAnswers } from '@helpers/corporations/quiz'
import { get_quiz_match } from '@helpers/api.minmatar.org/recruitment'
import { is_noindex_path } from '@helpers/seo'

const t = (key: keyof typeof ui['en']) => ui.en[key] as string
const NEW_YORK = -300

const answers: QuizAnswers = { activity: 'small_gangs', when: ['weekday_evenings', 'weekend_mornings'], experience: 'new_to_pvp', characters: null, size: 'small', offset: NEW_YORK }
const soltech: QuizMatch['corporation'] = {
    corporation_id: 1,
    corporation_name: 'Soltech Armada',
    fits_activity: true,
    activity_measure: 51,
    fits_when: true,
    when_kills: 46,
    region: 'US',
    region_pilots: 63,
    regions: ['US', 'EU'],
    fits_experience: true,
    need: null,
    new_pilots_line: 'Free ships in their hangars',
    fits_characters: false,
    capital_pilots: 0,
    fits_size: false,
    pilots: 108,
}
const texts = (corporation = soltech, given = answers) =>
    quiz_lines(t, 'en', given, corporation).map(({ fits, label, detail }) => `${fits ? '+' : '-'} ${label}: ${detail}`)

describe('the hours of each time', () => {
    it('says them in both styles of clock', () => {
        expect(QUIZ_TIMES.map((time) => quiz_hours_text(t, time))).toEqual([
            { h12: '6 AM to noon', h24: '06:00 to 12:00' },
            { h12: 'noon to 6 PM', h24: '12:00 to 18:00' },
            { h12: '6 PM to 11 PM', h24: '18:00 to 23:00' },
            { h12: '11 PM to 6 AM', h24: '23:00 to 06:00' },
        ])
    })
})

describe("the answers in the result's address", () => {
    const params = (extra = {}) => new URLSearchParams({ activity: 'mining', when: 'weekend_evenings,weekday_mornings', experience: 'experienced', size: 'either', offset: '600', ...extra })

    it('reads the answers', () => {
        expect(quiz_answers(params())).toEqual({ activity: 'mining', when: ['weekday_mornings', 'weekend_evenings'], experience: 'experienced', characters: null, size: 'either', offset: 600 })
    })

    it('reads alts and capitals from experienced pilots only', () => {
        expect(quiz_answers(params({ characters: 'capital_alts' }))?.characters).toBe('capital_alts')
        expect(quiz_answers(params({ characters: 'toString' }))?.characters).toBeNull()
        expect(quiz_answers(params({ characters: 'alts', experience: 'new_to_pvp' }))?.characters).toBeNull()
    })

    it('refuses a missing or unknown answer', () => {
        expect(quiz_answers(params({ activity: 'toString' }))).toBeNull()
        const missing = params()
        missing.delete('size')
        expect(quiz_answers(missing)).toBeNull()
    })

    it.each([
        ['daytime', ['weekday_mornings', 'weekend_mornings', 'weekday_afternoons', 'weekend_afternoons']],
        ['evenings', ['weekday_evenings', 'weekend_evenings']],
        ['late_nights', ['weekday_late_nights', 'weekend_late_nights']],
        ['weekends', ['weekend_mornings', 'weekend_afternoons', 'weekend_evenings', 'weekend_late_nights']],
    ])('still opens a result shared with the old answer "%s"', (when, picks) => {
        expect(quiz_answers(params({ when }))?.when).toEqual(picks)
    })

    it('leaves out unknown times, and needs one it knows', () => {
        expect(quiz_answers(params({ when: 'nights,weekday_evenings,weekday_evenings' }))?.when).toEqual(['weekday_evenings'])
        for (const when of ['', ',', 'toString', 'weekday_evening'])
            expect(quiz_answers(params({ when }))).toBeNull()
    })

    it.each(['99999', '1.5', 'abc', '', 'Infinity'])('plays on EVE time when the offset is "%s"', (offset) => {
        expect(quiz_answers(params({ offset }))?.offset).toBe(0)
    })

    it('stays out of search results', () => {
        expect(is_noindex_path('/alliance/corporations/quiz/result/')).toBe(true)
        expect(is_noindex_path('/alliance/corporations/quiz/')).toBe(false)
    })
})

describe('the link code', () => {
    it('is kept when it looks like one', () => {
        expect(link_code(new URLSearchParams({ via: 'K3X9QA' }))).toBe('k3x9qa')
        expect(link_code(new URLSearchParams({ via: '"><script>' }))).toBe('')
        expect(link_code(new URLSearchParams())).toBe('')
        expect(with_link_code('/a/', 'apply')).toBe('/a/?via=apply')
        expect(with_link_code('/a/', '')).toBe('/a/')
    })
})

describe('the lines of a result', () => {
    it('says why each answer fits, and shows the one that does not', () => {
        expect(texts()).toEqual([
            '+ Small gangs: 51% of their kills',
            '+ When you play: 46% of their kills',
            '+ New to PvP: Free ships in their hangars',
            '- Small and close-knit: 108 pilots',
        ])
    })

    it('leaves out the answers that fit anyone', () => {
        expect(texts(soltech, { ...answers, activity: 'everything', experience: 'experienced', size: 'either' }))
            .toEqual(['+ When you play: 46% of their kills'])
    })

    it('says what they ask for, and how little they fly then', () => {
        const strict = { ...soltech, fits_when: false, when_kills: 12, fits_experience: false, need: { kind: 'skill_points' as const, amount: 50_000_000 } }
        expect(texts(strict).slice(1, 3)).toEqual(['- When you play: 12% of their kills', '- New to PvP: Asks for 50M skill points'])
    })

    it('tells an experienced pilot what the corporation asks for', () => {
        const strict = { ...soltech, need: { kind: 'skill_points' as const, amount: 50_000_000 } }
        expect(texts(strict, { ...answers, experience: 'experienced' })[2]).toBe('+ Experienced: Asks for 50M skill points')
    })

    it('says whether the corporation flies the capitals they have', () => {
        const mine = { ...answers, experience: 'experienced' as const, characters: 'capital_alts' as const }
        expect(texts({ ...soltech, fits_characters: true, capital_pilots: 56 }, mine)).toContain('+ Alts and capitals: 56 capital pilots')
        expect(texts(soltech, mine)).toContain('- Alts and capitals: No capital pilots')
        expect(texts(soltech, { ...mine, activity: 'capitals' }).join()).not.toContain('Alts and capitals')
        expect(texts(soltech, { ...mine, characters: 'alts' }).join()).not.toContain('alts')
    })

    it('does not call a mining corporation made for new pilots', () => {
        const miners = { ...soltech, new_pilots_line: '' }
        expect(texts(miners, { ...answers, activity: 'mining', experience: 'new_to_eve' })[2]).toBe('+ New to EVE: No kills or skill points needed')
        expect(texts(miners, { ...answers, experience: 'new_to_eve' })[2]).toBe('+ New to EVE: Made for new pilots')
    })

    it('says who plays then, or when they fly instead, with too few kills', () => {
        const quiet = { ...soltech, when_kills: null }
        expect(texts(quiet)[1]).toBe('+ When you play: 63 pilots in USTZ')
        expect(texts({ ...quiet, region_pilots: 1 })[1]).toBe('+ When you play: 1 pilot in USTZ')
        expect(texts({ ...quiet, region_pilots: 0 })[1]).toBe('+ When you play: USTZ and EUTZ')
        expect(texts({ ...quiet, fits_when: false, region: null, region_pilots: 0 })[1]).toBe('- When you play: USTZ and EUTZ')
    })

    it('claims nothing while the stats are missing', () => {
        const unknown = { ...soltech, fits_activity: false, activity_measure: 0, pilots: null }
        const lines = texts(unknown)
        expect(lines[0]).toBe('- Small gangs: ')
        expect(lines[3]).toBe('- Small and close-knit: ')
    })

    it('says none instead of 0', () => {
        const miners = { ...soltech, fits_activity: false, activity_measure: 0 }
        expect(texts(miners, { ...answers, activity: 'mining' })[0]).toBe('- Mining: None in the Mining tribe')
    })

    it('says whether they fly black ops, not how many', () => {
        const given = { ...answers, activity: 'black_ops' as const }
        expect(texts({ ...soltech, activity_measure: null }, given)[0]).toBe('+ Black ops: They fly black ops')
        expect(texts({ ...soltech, activity_measure: null, fits_activity: false }, given)[0]).toBe('- Black ops: Few or no black ops pilots')
    })
})

describe('the other corporations', () => {
    const other = { corporation_id: 2, corporation_name: 'Rattini Tribe', when_kills: 44, region: 'US' as const, region_pilots: 23 }

    it('says why each is worth a look', () => {
        const text = (reason: object) => quiz_other_text(t, { ...other, need: null, ...reason } as any)
        expect(text({ reason: 'also_fits' })).toEqual({ reason: 'Also a good fit', when: '44% of kills when you play' })
        expect(text({ reason: 'also_fits', when_kills: null }).when).toBe('23 pilots in USTZ')
        expect(text({ reason: 'after_academy' }).reason).toBe('After the Academy')
        expect(text({ reason: 'need', need: { kind: 'kills', amount: null } }).reason).toBe('Once you have some kills')
        expect(text({ reason: 'need', need: { kind: 'skill_points', amount: 50_000_000 } }).reason).toBe('Once you have 50M skill points')
        expect(text({ reason: 'when' }).reason).toBe('Flies when you play')
    })
})

describe('asking the API for the match', () => {
    afterEach(() => vi.unstubAllGlobals())

    // The API refuses "null" as an answer.
    it('sends alts and capitals only when asked', async () => {
        const fetch_mock = vi.fn(async () => new Response('{}', { status: 200 }))
        vi.stubGlobal('fetch', fetch_mock)
        for (const characters of [null, 'alts'] as const)
            await get_quiz_match({ activity: 'mining', when: ['weekday_evenings', 'weekend_mornings'], offset: -300, experience: 'experienced', characters, size: 'big' })
        const sent = (fetch_mock.mock.calls as unknown as [string][]).map(([url]) => new URL(url, 'http://api').searchParams)
        expect(sent.map((query) => query.get('characters'))).toEqual([null, 'alts'])
        expect(sent[0].get('size')).toBe('big')
        expect(sent[0].getAll('when')).toEqual(['weekday_evenings', 'weekend_mornings'])
        expect(sent[0].get('offset')).toBe('-300')
    })
})
