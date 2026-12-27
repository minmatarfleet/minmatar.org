import { expect, test } from 'vitest'

import { mentor_request } from '../../rust/fixtures/features/mentors'
import { learning_tabs } from '@helpers/page_tabs'
import { has_mentor_settings, mentor_program_path, mentor_program_section, mentor_program_tabs, plays_text, your_classes } from '@helpers/mentors'

const booked = (id: number, starts_at: string, overrides = {}) => mentor_request({ id, status: 'booked', starts_at, ...overrides })

test('your classes: requests, then what needs an answer, then booked by date, then what waits for a mentor', () => {
    const rows = your_classes(
        [
            mentor_request({ id: 1 }),
            booked(2, '2026-12-30T01:00:00Z'),
            booked(3, '2026-12-20T01:00:00Z', { can_give_feedback: true }),
        ],
        {
            asks: [mentor_request({ id: 4, created_at: '2026-12-22T00:00:00Z' }), mentor_request({ id: 5, created_at: '2026-12-21T00:00:00Z' })],
            to_close: [booked(6, '2026-12-19T01:00:00Z', { can_give_feedback: true })],
            booked: [booked(7, '2026-12-31T01:00:00Z'), booked(8, '2026-12-29T01:00:00Z')],
        },
    )
    expect(rows.map(({ request, side, state }) => [request.id, side, state])).toEqual([
        [5, 'mentor', 'asking'],
        [4, 'mentor', 'asking'],
        [6, 'mentor', 'feedback'],
        [3, 'pilot', 'feedback'],
        [8, 'mentor', 'booked'],
        [2, 'pilot', 'booked'],
        [7, 'mentor', 'booked'],
        [1, 'pilot', 'waiting'],
    ])
    expect(your_classes([], null)).toEqual([])
})

test('the gear is for mentors and pilots who asked to mentor', () => {
    expect(has_mentor_settings({ is_mentor: true, mentor_status: 'approved' })).toBe(true)
    expect(has_mentor_settings({ is_mentor: false, mentor_status: 'applied' })).toBe(true)
    for (const mentor_status of ['declined', 'removed', null])
        expect(has_mentor_settings({ is_mentor: false, mentor_status })).toBe(false)
    expect(has_mentor_settings(null)).toBe(false)
})

test('the program opens on People, whose tab counts who asked to mentor', () => {
    expect(mentor_program_section('classes')).toBe('classes')
    // The old address of People.
    expect(mentor_program_section('mentors')).toBe('people')
    expect(mentor_program_path('metrics')).toBe('/learning/manage/?screen=mentors&section=metrics')
    const tabs = (count: number) => mentor_program_tabs((key) => key, (path) => path, count)
    expect(tabs(2).map(({ id, meta }) => [id, meta])).toEqual([['people', '2'], ['classes', undefined], ['reports', undefined], ['metrics', undefined]])
    expect(tabs(0)[0].meta).toBeUndefined()
})

test('a pilot’s times are said once when the week and the weekend are the same', () => {
    const labels = { weekdays: 'Weekdays', weekends: 'Weekends' }
    expect(plays_text({ weekday_brackets: ['USTZ'], weekend_brackets: ['USTZ'], days: [] }, labels)).toBe('USTZ')
    expect(plays_text({ weekday_brackets: ['USTZ'], weekend_brackets: ['EUTZ', 'AUTZ'], days: [] }, labels)).toBe('Weekdays USTZ, Weekends EUTZ · AUTZ')
})

test('the Learning Center tabs carry the count and the gear for a mentor, and are the plain four without an answer', () => {
    const tabs = (me: Parameters<typeof learning_tabs>[2]) => learning_tabs((key) => key, (path) => path, me)
    expect(tabs(null).map(({ id, meta }) => [id, meta])).toEqual([['guides', undefined], ['roles', undefined], ['mentors', undefined], ['skillplans', undefined]])
    const mentor = tabs({ is_mentor: true, mentor_status: 'approved', open_asks: 3 })
    expect(mentor.find(({ id }) => id === 'mentors')).toMatchObject({ meta: '3', flag: 'attention' })
    expect(mentor.at(-1)).toMatchObject({ id: 'settings', icon: 'cog', href: '/learning/mentors/settings/' })
})
