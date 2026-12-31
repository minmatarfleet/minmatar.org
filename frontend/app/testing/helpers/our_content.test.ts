import { afterAll, beforeAll, describe, expect, test, vi } from 'vitest'

import type { PostListUI } from '@dtypes/layout_components'
import { WALL, by_eve_year, card_title, cards_on, content_cards, find_series, post_day, reading_order, sentence_case, wall_rows } from '@helpers/our_content'
import type { ContentCard } from '@helpers/our_content'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

let next_id = 1
const post = (title: string, tag: string, fields: Partial<PostListUI> = {}): PostListUI => {
    const post_id = next_id++
    return {
        post_id,
        title,
        state: 'published',
        slug: `post-${post_id}`,
        date_posted: '2026-11-20T12:00:00Z',
        user_id: 7,
        author: { character_id: 1, character_name: 'Author' },
        tags: tag ? [tag] : [],
        image: `https://i.redd.it/${post_id}.png`,
        ...fields,
    }
}
const tabs = (posts: PostListUI[]) => content_cards(posts).map(({ tab, series }) => [tab, series])

describe('content_cards', () => {
    test('a post goes to the tab of its tag, and to its series', () => {
        expect(tabs([
            post('War', 'Videos'), post('Rats', 'Propaganda'), post('200B down', 'Dispatches'),
            post('Paper', 'Metropolis'), post('Bulletin', 'Frontlines'),
            post('RUST AND BLOOD - CH01 It is a trap', 'Rust and Blood'), post('WAIFU WARS - E02 Back', 'Waifu Wars'),
        ])).toEqual([
            ['videos', null], ['posters', null], ['dispatches', null],
            ['newspapers', 'metropolis'], ['newspapers', 'frontlines'],
            ['comics', 'rust-and-blood'], ['comics', 'waifu-wars'],
        ])
    })

    test('a video names its series in its title when the tag does not', () => {
        expect(tabs([post('EvE Online - The Cope - The Imperium Retreats', 'Videos'), post('MDN E06 - Is The Scope lying?', 'Videos')]))
            .toEqual([['videos', 'the-cope'], ['videos', 'metro-daily-news']])
    })

    test('a newspaper posted as propaganda is a newspaper', () => {
        expect(tabs([post('EXTRA! EXTRA! Bleak Lands Talks Fail!', 'Propaganda')])).toEqual([['newspapers', null]])
    })

    test("the monthly reports' own Reddit posts, unknown tags and untagged posts are on no tab", () => {
        expect(content_cards([
            post('Monthly Frontline Report - November YC128', 'Dispatches'),
            post('Amamake Economic Report - November YC128', 'Dispatches'),
            post('Notes', 'Something new'),
            post('Notes 2', ''),
        ])).toEqual([])
    })

    test('newest first, and the copy that knows its series is the one kept', () => {
        const image = 'https://i.redd.it/same.png'
        const cards = content_cards([
            post('Old poster', 'Propaganda', { date_posted: '2026-01-01T00:00:00Z' }),
            post('FRT CAUGHT ', 'Propaganda', { image, date_posted: '2026-09-05T13:00:00Z' }),
            post('EXTRA! FRT CAUGHT', 'Frontlines', { image, date_posted: '2026-09-05T12:00:00Z' }),
        ])
        expect(cards.map(({ series, title }) => [series, title])).toEqual([['frontlines', 'Extra! FRT caught'], [null, 'Old poster']])
    })

    test('a picture nobody has measured has no ratio', () => {
        const [measured, unknown] = content_cards([post('A', 'Propaganda', { image_width: 300, image_height: 600 }), post('B', 'Propaganda')])
        expect([measured.ratio, unknown.ratio]).toEqual([0.5, null])
    })

    test('cards_on narrows a tab to one series', () => {
        const cards = content_cards([post('A', 'Metropolis'), post('B', 'Frontlines'), post('C', 'Videos')])
        expect(cards_on(cards, 'newspapers')).toHaveLength(2)
        expect(cards_on(cards, 'newspapers', 'frontlines').map(({ title }) => title)).toEqual(['B'])
    })
})

test('only Videos and Newspapers have series, and only their own', () => {
    expect(find_series('videos', 'the-cope')).toBe('the-cope')
    expect(find_series('newspapers', 'the-cope')).toBeNull()
    expect(find_series('comics', 'waifu-wars')).toBeNull()
    expect(find_series('videos', '"><script>')).toBeNull()
    expect(find_series('videos', null)).toBeNull()
})

describe('dates', () => {
    const now = new Date('2026-12-27T00:00:00Z')

    test('another EVE year is written out', () => {
        expect(post_day('en', '2026-11-29T18:00:00Z', now)).toBe('Sun 29 Nov')
        expect(post_day('en', '2025-01-20T18:00:00Z', now)).toBe('20 Jan 2025, YC127')
    })

    test('years are groups, newest first', () => {
        const cards = content_cards([post('A', 'Propaganda', { date_posted: '2025-12-31T23:59:00Z' }), post('B', 'Propaganda', { date_posted: '2026-01-01T00:01:00Z' })])
        expect(by_eve_year(cards).map(({ year, cards }) => [year, cards.length])).toEqual([[128, 1], [127, 1]])
    })
})

describe('titles', () => {
    test.each([
        ['AAR: CVA REFUSE ROUND THREE AFTER MINMATAR LEARN TO FLY THEIR NEW DOCTRINE', 'CVA refuse round three after Minmatar learn to fly their new doctrine', null],
        ['AAR: 350B DOWN IN KAMELA', '350B down in Kamela', null],
        ['EvE Online - The Cope - The Battle of Amamake II (Reddit)', 'The Battle of Amamake II', null],
        ['MDN E06 - Is The Scope lying?', 'Is The Scope lying?', null],
        ['WAIFU WARS - E06 MINMIL GOES NUCLEAR - Read from R2L', 'MINMIL goes nuclear', 6],
        ['The Cope', 'The Cope', null],
        ['Merry Christmas from Minmatar Fleet', 'Merry Christmas from Minmatar Fleet', null],
    ])('%s', (raw, title, number) => {
        expect(card_title(raw)).toEqual({ title, number })
    })

    test('only a shouted title is rewritten', () => {
        expect(sentence_case('New Viceroy abandons LOWSEC')).toBe('New Viceroy abandons LOWSEC')
        expect(sentence_case('IT WORKS! KBP7-G IS OURS')).toBe('It works! KBP7-G is ours')
    })

    test('comics read from the first chapter, and one without a number is last', () => {
        const cards = content_cards([post('WAIFU WARS - E02 B', 'Waifu Wars'), post('Special', 'Waifu Wars'), post('WAIFU WARS - E01 A', 'Waifu Wars')])
        expect(reading_order(cards).map(({ number }) => number)).toEqual([1, 2, null])
    })
})

describe('wall_rows', () => {
    const cards = (...ratios: (number | null)[]) => ratios.map((ratio) => ({ ratio }) as ContentCard)
    const height = (row: ContentCard[]) =>
        (WALL.width - (row.length - 1) * WALL.gap) / row.reduce((sum, { ratio }) => sum + (ratio ?? WALL.unknown_ratio), 0)

    test('every full row fits the page at the wall height or less, and nothing is lost', () => {
        const wall = cards(0.8, 0.7, 1.8, 0.6, 0.7, 4.2, 0.5, 0.5, 1.5, 0.9, 1, 1)
        const rows = wall_rows(wall)
        expect(rows.flatMap((row) => row.cards)).toEqual(wall)
        for (const row of rows.slice(0, -1)) {
            expect(row.rest).toBe(0)
            expect(height(row.cards)).toBeLessThanOrEqual(WALL.height)
        }
    })

    test('the last row leaves its space empty instead of stretching', () => {
        const [row] = wall_rows(cards(0.7, null))
        expect(row.rest).toBeGreaterThan(0)
        expect(WALL.height * (1.4 + row.rest)).toBeCloseTo(WALL.width - WALL.gap)
    })

    test('stops after the rows asked for', () => {
        expect(wall_rows(cards(4, 4, 4, 4), 2)).toHaveLength(2)
        expect(wall_rows([])).toEqual([])
    })
})
