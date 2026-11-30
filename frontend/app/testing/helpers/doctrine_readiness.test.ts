import { describe, expect, it } from 'vitest'
import {
    DOCTRINE_READINESS_MAX_LENGTH,
    doctrine_readiness,
    doctrine_readiness_line,
    format_doctrine_readiness,
    skills_read,
} from '@helpers/corporations/doctrine_readiness'

const cell = (ready: number) => ({ column: 'dps', ships: 4, ready, state: 'ready', seats: 1, days: null })
// seats: ships the player can bring at once (one per account); cells.ready
// counts flyable fittings, which a single pilot can have several of.
const doctrine = (name: string, seats: number, ...ready: number[]) => ({
    doctrine_id: name.length, name, strategic: false, ship_type_id: 1, seats, cells: ready.map(cell),
})
const overview = (...doctrines: ReturnType<typeof doctrine>[]) => ({
    accounts: [{ number: 1, characters: [{ skill_points: 5_000_000 }] }], unplaced: [], bring: { academy: false, seats: 0, columns: [], doctrines },
}) as any

describe('doctrine_readiness', () => {
    it('counts ships the player can bring, not flyable fittings; drops doctrines with none, most first', () => {
        // One pilot who can fly three Hurricane fittings brings one Hurricane.
        const rows = doctrine_readiness(overview(doctrine('Ferox', 2, 1), doctrine('Hurricane', 1, 2, 1), doctrine('Kiki', 0, 0, 0)))
        expect(rows).toEqual([{ name: 'Ferox', ready: 2 }, { name: 'Hurricane', ready: 1 }])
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

describe('doctrine_readiness_line', () => {
    it('lists ready ships', () => {
        expect(doctrine_readiness_line(overview(doctrine('Hurricane', 2, 3)))).toBe('Hurricane (2)')
    })

    it('says none yet when the overview was read and nothing is ready', () => {
        expect(doctrine_readiness_line(overview(doctrine('Kiki', 0, 0)))).toBe('none yet')
    })

    it('labels an Academy main\'s line, within the length budget', () => {
        const academy = overview(...Array.from({ length: 40 }, (_, i) => doctrine(`Doctrine number ${i}`, 1, 1)))
        academy.bring.academy = true
        const line = doctrine_readiness_line(academy)
        expect(line.endsWith('(Academy fits)')).toBe(true)
        expect(line.length).toBeLessThanOrEqual(DOCTRINE_READINESS_MAX_LENGTH)
    })
})

describe('skills_read', () => {
    it('is false when no character has skill points yet', () => {
        const fresh = overview(doctrine('Kiki', 0, 0))
        fresh.accounts[0].characters[0].skill_points = 0
        expect(skills_read(fresh)).toBe(false)
        expect(skills_read(null)).toBe(false)
    })

    it('is true when any character has skills, placed or not', () => {
        const unplaced = { accounts: [], unplaced: [{ skill_points: 1 }] } as any
        expect(skills_read(unplaced)).toBe(true)
    })
})
