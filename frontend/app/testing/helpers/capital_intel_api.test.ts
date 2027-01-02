// @vitest-environment node
import { afterAll, beforeAll, beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import { add_capital_target, get_capital_pilots, remove_capital_target } from '@helpers/api.minmatar.org/capital_intel'
import { CAPITAL_HULLS, day_label, month_label } from '@helpers/capital_intel'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const calls = () => client.api_request.mock.calls.map(([url, options]) => [url.split('/api/intel/capitals/')[1], options.method ?? 'GET', options.body])

beforeEach(() => client.api_request.mockReset())

test('each capital intel call asks its endpoint as the viewer', async () => {
    await get_capital_pilots('token', 99000901)
    await add_capital_target('token', { alliance_id: 99000901 })
    await remove_capital_target('token', 99000901)

    expect(calls()).toEqual([
        ['targets/99000901/pilots', 'GET', undefined],
        ['targets', 'POST', { alliance_id: 99000901 }],
        ['targets/99000901', 'DELETE', undefined],
    ])
    expect(client.api_request.mock.calls.every(([, options]) => options.token === 'token')).toBe(true)
})

test('changes keep the reason the backend gives, reads get a label', async () => {
    await get_capital_pilots('token', 3)
    await add_capital_target('token', { alliance_id: 3 })

    expect(client.api_request.mock.calls.map(([, options]) => options.error)).toEqual(['Error fetching capital pilots', undefined])
})

test('months read in EVE time, and a missing one is a dash', () => {
    expect(day_label('en', '2026-12-10')).toBe('Thu 10 Dec')
    expect(day_label('en', null)).toBe('—')
    expect(month_label('en', '2026-12-01')).toBe('Dec 2026')
    expect(month_label('en', '2026-11-30T23:30:00Z')).toBe('Nov 2026')
    expect(month_label('de', '2026-12-01')).toBe('Dez. 2026')
    expect(month_label('en', null)).toBe('—')
    expect(month_label('en', 'not a date')).toBe('—')
})

test('the six capital classes are the ones the backend counts', () => {
    expect(CAPITAL_HULLS.map((hull) => hull.id)).toEqual([485, 4594, 547, 1538, 659, 30])
})
