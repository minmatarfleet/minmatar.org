/** Manage timers: which timers each view lists, now that verifying and duplicates live there. */
import { describe, expect, it } from 'vitest'

import type { StructureTimer } from '@dtypes/api.minmatar.org'
import { duplicate_timers, timer_in_view } from '@helpers/manage_intel'

const NOW = new Date('2026-12-27T18:00:00Z')
const timer = (id: number, at: string, over: Partial<StructureTimer> = {}) =>
    ({ id, name: `Timer ${id}`, system_name: 'Amamake', timer: at, repair_ends: null, ...over }) as StructureTimer

describe('timer_in_view', () => {
    it('keeps a timer that is out in Upcoming until its structure has repaired', () => {
        const out = timer(1, '2026-12-27T17:50:00Z', { repair_ends: '2026-12-27T18:05:00Z' })
        expect(timer_in_view(out, 'upcoming', NOW)).toBe(true)
        expect(timer_in_view(out, 'past', NOW)).toBe(false)
        const later = new Date('2026-12-27T18:06:00Z')
        expect(timer_in_view(out, 'upcoming', later)).toBe(false)
        expect(timer_in_view(out, 'past', later)).toBe(true)
    })

    it('goes by the timer when there is no repair time', () => {
        expect(timer_in_view(timer(1, '2026-12-27T17:50:00Z'), 'upcoming', NOW)).toBe(false)
    })
})

describe('duplicate_timers', () => {
    it('lists every report of a timer in the same system at the same second', () => {
        const at = '2026-12-28T03:00:00Z'
        const twice = [timer(1, at), timer(2, at, { system_name: 'amamake' })]
        const found = duplicate_timers([...twice, timer(3, at, { system_name: 'Huola' }), timer(4, '2026-12-28T03:00:01Z')])
        expect(found.map(({ id }) => id)).toEqual([1, 2])
    })

    it('is empty when nothing was reported twice', () => {
        expect(duplicate_timers([timer(1, '2026-12-28T03:00:00Z')])).toEqual([])
    })
})
