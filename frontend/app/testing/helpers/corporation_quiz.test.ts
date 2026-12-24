import { afterEach, describe, expect, it, vi } from 'vitest'

import { ui } from '@i18n/ui'
import type { QuizMatch } from '@dtypes/api.minmatar.org'
import { in_hours, link_code, QUIZ_HOURS, quiz_answers, quiz_lines, quiz_other_text, quiz_region, with_link_code } from '@helpers/corporations/quiz'
import type { QuizAnswers } from '@helpers/corporations/quiz'
import { get_quiz_match } from '@helpers/api.minmatar.org/recruitment'
import { is_noindex_path } from '@helpers/seo'

const t = (key: keyof typeof ui['en']) => ui.en[key] as string
const BERLIN = 60
const NEW_YORK = -300
const SYDNEY = 600

const answers: QuizAnswers = { activity: 'small_gangs', when: 'evenings', experience: 'new_to_pvp', characters: null, size: 'small', offset: NEW_YORK }
const soltech: QuizMatch['corporation'] = {
    corporation_id: 1,
    corporation_name: 'Soltech Armada',
    fits_activity: true,
    activity_measure: 51,
    fits_region: true,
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

describe('the region a pilot plays in', () => {
    it.each([
        ['evenings', NEW_YORK, 'US'],
        ['evenings', BERLIN, 'EU'],
        ['evenings', SYDNEY, 'AU'],
        ['weekends', BERLIN, 'EU'],
        // Mornings in Sydney are evenings in New York.
        ['daytime', SYDNEY, 'US'],
        ['late_nights', BERLIN, 'US'],
        ['late_nights', NEW_YORK, 'AU'],
        ['daytime', BERLIN, 'AU'],
    ] as const)('%s at %i minutes from EVE time is %s', (when, offset, region) => {
        expect(quiz_region(when, offset)).toBe(region)
    })

    it('lights late nights on both sides of midnight', () => {
        const lit = Array.from({ length: 24 }, (_, hour) => hour).filter((hour) => in_hours(hour, QUIZ_HOURS.late_nights))
        expect(lit).toEqual([0, 1, 2, 3, 23])
    })
})

describe("the answers in the result's address", () => {
    const params = (extra = {}) => new URLSearchParams({ activity: 'mining', when: 'weekends', experience: 'experienced', size: 'either', offset: '600', ...extra })

    it('reads the answers', () => {
        expect(quiz_answers(params())).toEqual({ activity: 'mining', when: 'weekends', experience: 'experienced', characters: null, size: 'either', offset: 600 })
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

    it.each(['99999', 'abc', '', 'Infinity'])('plays on EVE time when the offset is "%s"', (offset) => {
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
            '+ US evenings: 63 pilots in USTZ',
            '+ New to PvP: Free ships in their hangars',
            '- Small and close-knit: 108 pilots',
        ])
    })

    it('leaves out the answers that fit anyone', () => {
        expect(texts(soltech, { ...answers, activity: 'everything', experience: 'experienced', size: 'either' }))
            .toEqual(['+ US evenings: 63 pilots in USTZ'])
    })

    it('says what they ask for, and when they fly instead', () => {
        const strict = { ...soltech, fits_region: false, fits_experience: false, need: { kind: 'skill_points' as const, amount: 50_000_000 } }
        expect(texts(strict).slice(1, 3)).toEqual(['- US evenings: USTZ and EUTZ', '- New to PvP: Asks for 50M skill points'])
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

    it('names no region for hours that are somebody else\'s evening', () => {
        expect(texts(soltech, { ...answers, when: 'late_nights', offset: BERLIN })[1]).toBe('+ Late nights: 63 pilots in USTZ')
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
    const other = { corporation_id: 2, corporation_name: 'Rattini Tribe', region_pilots: 23 }

    it('says why each is worth a look', () => {
        const text = (reason: object, given = answers) => quiz_other_text(t, given, { ...other, need: null, ...reason } as any)
        expect(text({ reason: 'also_fits' })).toEqual({ reason: 'Also a good fit', pilots: '23 pilots in USTZ' })
        expect(text({ reason: 'after_academy' }).reason).toBe('After the Academy')
        expect(text({ reason: 'need', need: { kind: 'kills', amount: null } }).reason).toBe('Once you have some kills')
        expect(text({ reason: 'need', need: { kind: 'skill_points', amount: 50_000_000 } }).reason).toBe('Once you have 50M skill points')
        expect(text({ reason: 'region' }).reason).toBe('Flies in US evenings')
        expect(text({ reason: 'region' }, { ...answers, when: 'weekends', offset: SYDNEY }).reason).toBe('Flies on AU weekends')
        expect(text({ reason: 'region' }, { ...answers, when: 'daytime', offset: SYDNEY }).reason).toBe('Flies in USTZ')
    })
})

describe('asking the API for the match', () => {
    afterEach(() => vi.unstubAllGlobals())

    // The API refuses "null" as an answer.
    it('sends alts and capitals only when asked', async () => {
        const fetch_mock = vi.fn(async () => new Response('{}', { status: 200 }))
        vi.stubGlobal('fetch', fetch_mock)
        for (const characters of [null, 'alts'] as const)
            await get_quiz_match({ activity: 'mining', region: 'EU', experience: 'experienced', characters, size: 'big' })
        const sent = (fetch_mock.mock.calls as unknown as [string][]).map(([url]) => new URL(url, 'http://api').searchParams)
        expect(sent.map((query) => query.get('characters'))).toEqual([null, 'alts'])
        expect(sent[0].get('size')).toBe('big')
    })
})
