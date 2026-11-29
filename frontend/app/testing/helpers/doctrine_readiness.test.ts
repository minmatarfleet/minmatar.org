import { describe, expect, it } from 'vitest'
import {
    DOCTRINE_READINESS_MAX_LENGTH,
    doctrine_readiness,
    format_doctrine_readiness,
} from '@helpers/corporations/doctrine_readiness'

const cell = (ready: number) => ({ column: 'dps', ships: 4, ready, state: 'ready', seats: 1, days: null })
const doctrine = (name: string, ...ready: number[]) => ({
    doctrine_id: name.length, name, strategic: false, ship_type_id: 1, seats: 1, cells: ready.map(cell),
})
const overview = (...doctrines: ReturnType<typeof doctrine>[]) => ({
    accounts: [], unplaced: [], bring: { academy: false, seats: 0, columns: [], doctrines },
}) as any

describe('doctrine_readiness', () => {
    it('sums ready ships per doctrine, drops doctrines with none, most ready first', () => {
        const rows = doctrine_readiness(overview(doctrine('Ferox', 1), doctrine('Hurricane', 2, 1), doctrine('Kiki', 0, 0)))
        expect(rows).toEqual([{ name: 'Hurricane', ready: 3 }, { name: 'Ferox', ready: 1 }])
    })

    it('is empty without an overview', () => {
        expect(doctrine_readiness(null)).toEqual([])
    })
})

describe('format_doctrine_readiness', () => {
    it('lists doctrines with their counts', () => {
        expect(format_doctrine_readiness([{ name: 'Hurricane', ready: 3 }, { name: 'Ferox', ready: 1 }])).toBe('Hurricane (3), Ferox (1)')
    })

    it('is empty when nothing is ready', () => {
        expect(format_doctrine_readiness([])).toBe('')
    })

    it('stays within the length the description budgets for', () => {
        const rows = Array.from({ length: 40 }, (_, i) => ({ name: `Doctrine number ${i}`, ready: 1 }))
        const line = format_doctrine_readiness(rows)
        expect(line.length).toBeLessThanOrEqual(DOCTRINE_READINESS_MAX_LENGTH)
        expect(line.endsWith('…')).toBe(true)
    })
})
