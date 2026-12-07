/**
 * create_structure_timer: a 409 from the API (the timer is already on the
 * board, IND-11 follow-up) throws TimerAlreadyReportedError carrying that
 * timer; a 200 returns the new timer.
 */
import { afterEach, expect, test, vi } from 'vitest'

import { create_structure_timer, TimerAlreadyReportedError } from '@helpers/api.minmatar.org/structures'
import type { StructureTimerRequest } from '@dtypes/api.minmatar.org'

const REQUEST = {
    selected_item_window: '',
    structure_name: 'Testing',
    location: 'Sosala',
    timer: '2026-12-20T12:00:00Z',
    corporation_name: 'Enemy Corp',
    state: 'armor',
    type: 'fortizar',
} as StructureTimerRequest

afterEach(() => {
    vi.unstubAllGlobals()
})

test('a 409 throws TimerAlreadyReportedError with the existing timer', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ detail: 'Already reported', timer: { id: 77 } }), { status: 409 })))
    const error = await create_structure_timer('token', REQUEST).catch((failure) => failure)
    expect(error).toBeInstanceOf(TimerAlreadyReportedError)
    expect(error.timer).toEqual({ id: 77 })
})

test('a 200 returns the new timer', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ id: 9 }), { status: 200 })))
    expect(await create_structure_timer('token', REQUEST)).toEqual({ id: 9 })
})
