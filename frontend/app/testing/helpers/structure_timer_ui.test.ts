import { describe, expect, it, vi } from 'vitest'

vi.mock('@helpers/api.minmatar.org/structures', () => ({ get_structure_timers: vi.fn() }))

import { get_structure_timers } from '@helpers/api.minmatar.org/structures'
import { fetch_structure_timer_by_id, fetch_structure_timers } from '@helpers/fetching/structures'
import type { StructureTimer } from '@dtypes/api.minmatar.org'

const TIMER = {
    id: 9,
    name: 'Gate Camp Keep',
    state: 'armor',
    type: 'fortizar',
    timer: '2026-12-20T12:00:00Z',
    created_at: '2026-12-19T12:00:00Z',
    updated_at: '2026-12-19T13:00:00Z',
    created_by: null,
    updated_by: 4,
    system_name: 'Amamake',
    corporation_name: 'Rattini',
    alliance_name: null,
    structure_id: null,
    campaign_id: null,
    fitting: null,
    repair_ends: '2026-12-20T12:15:00Z',
} as StructureTimer

describe('structure timer UI', () => {
    it('keeps repair_ends on the board and on the card Verify swaps in', async () => {
        vi.mocked(get_structure_timers).mockResolvedValue([TIMER])

        const [listed] = await fetch_structure_timers('token')
        const swapped = await fetch_structure_timer_by_id('token', 9)

        expect(listed.repair_ends).toBe('2026-12-20T12:15:00Z')
        expect(swapped).toEqual(listed)
    })

    it('reads a missing repair_ends from an older backend as null', async () => {
        const { repair_ends: _, ...old } = TIMER
        vi.mocked(get_structure_timers).mockResolvedValue([old as StructureTimer])

        const swapped = await fetch_structure_timer_by_id('token', 9)

        expect(swapped?.repair_ends).toBeNull()
    })
})
