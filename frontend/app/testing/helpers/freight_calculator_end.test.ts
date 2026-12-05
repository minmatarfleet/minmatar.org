import { beforeEach, describe, expect, it, vi } from 'vitest'

import { amamake_destinations } from '../../rust/fixtures/features/freight'

const sde_rows = vi.hoisted(() => ({ rows: [] as { security: number }[], fail: false }))

vi.mock('@helpers/sde_db', () => ({
    sde_db: {
        select: () => ({
            from: () => ({
                where: () => ({
                    limit: async () => {
                        if (sde_rows.fail)
                            throw new Error('no SDE')
                        return sde_rows.rows
                    },
                }),
            }),
        }),
    },
}))

vi.mock('@helpers/api.minmatar.org/freights', () => ({
    get_contracts: vi.fn(),
    get_freight_destinations: vi.fn(async () => amamake_destinations),
    get_freight_quote_options: vi.fn(),
    get_freight_systems: vi.fn(),
}))

const { freight_calculator_end } = await import('@helpers/fetching/freights')
const { get_system_security } = await import('@helpers/sde/map')

beforeEach(() => {
    sde_rows.rows = []
    sde_rows.fail = false
})

describe('get_system_security', () => {
    it('reads the raw SDE security of a system', async () => {
        sde_rows.rows = [{ security: 0.438761248111 }]
        expect(await get_system_security(30002537)).toBe(0.438761248111)
    })

    it('is null for an unknown system', async () => {
        expect(await get_system_security(1)).toBeNull()
    })
})

describe('freight_calculator_end', () => {
    it('carries the system security for the route field', async () => {
        sde_rows.rows = [{ security: 0.438761248111 }]
        const end = await freight_calculator_end(30002537, 'Amamake', null)
        expect(end.security).toBe(0.438761248111)
        expect(end.location_id).toBe(1022167642188)
    })

    it('still opens when the SDE lookup fails', async () => {
        sde_rows.fail = true
        const end = await freight_calculator_end(30002537, 'Amamake', null)
        expect(end.security).toBeNull()
        expect(end.destinations).toBe(amamake_destinations)
    })

    it('is empty without a system', async () => {
        expect(await freight_calculator_end(null, null, null)).toEqual({
            system_id: null, system_name: null, security: null, location_id: null, destinations: null,
        })
    })
})
