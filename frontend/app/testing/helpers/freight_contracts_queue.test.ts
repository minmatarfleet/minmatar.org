import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { FreightContract } from '@dtypes/api.minmatar.org'

const api = vi.hoisted(() => ({ contracts: [] as unknown[] }))

vi.mock('@helpers/api.minmatar.org/freights', () => ({
    get_contracts: vi.fn(async () => api.contracts),
    get_freight_destinations: vi.fn(),
    get_freight_quote_options: vi.fn(),
    get_freight_systems: vi.fn(),
}))

const { fetch_freight_contracts, freight_contract_expiry } = await import('@helpers/fetching/freights')

const HOUR = 60 * 60 * 1000
const NOW = new Date('2026-12-06T12:00:00Z')

function contract(contract_id: number, fields: Partial<FreightContract> = {}): FreightContract {
    return {
        kind: 'standard',
        contract_id,
        status: 'outstanding',
        start_location_name: 'Jita',
        end_location_name: 'Amamake',
        volume: 1000,
        collateral: 0,
        reward: 1,
        date_issued: '2026-12-01T00:00:00Z',
        date_completed: null,
        date_expired: null,
        issuer_id: 1,
        issuer_character_name: 'Pilot',
        completed_by_id: null,
        completed_by_character_name: null,
        updated_at: null,
        ...fields,
    } as FreightContract
}

describe('fetch_freight_contracts', () => {
    beforeEach(() => {
        api.contracts = []
    })

    it('keeps the backend queue order for open contracts', async () => {
        api.contracts = [
            contract(3, { kind: 'express', date_issued: '2026-12-03T00:00:00Z' }),
            contract(1, { date_issued: '2026-12-01T00:00:00Z' }),
            contract(2, { date_issued: '2026-12-02T00:00:00Z' }),
            contract(9, { issuer_id: null }),
        ]

        const ids = (await fetch_freight_contracts(false)).map(row => row.contract_id)

        expect(ids).toEqual([3, 1, 2])
    })

    it('still lists history newest first', async () => {
        api.contracts = [
            contract(1, { status: 'finished', date_completed: '2026-12-01T00:00:00Z' }),
            contract(2, { status: 'finished', date_completed: '2026-12-02T00:00:00Z' }),
        ]

        const ids = (await fetch_freight_contracts(true)).map(row => row.contract_id)

        expect(ids).toEqual([2, 1])
    })
})

describe('freight_contract_expiry', () => {
    const expiring_in = (hours: number) => new Date(NOW.getTime() + hours * HOUR).toISOString()

    it('pulses within 6 hours and turns red within a day', () => {
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: expiring_in(5) }, NOW)).toBe('imminent')
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: expiring_in(6) }, NOW)).toBe('imminent')
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: expiring_in(20) }, NOW)).toBe('soon')
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: expiring_in(30) }, NOW)).toBeNull()
    })

    it('never flags a taken, lapsed or undated contract', () => {
        expect(freight_contract_expiry({ status: 'in_progress', date_expired: expiring_in(2) }, NOW)).toBeNull()
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: expiring_in(-1) }, NOW)).toBeNull()
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: null }, NOW)).toBeNull()
    })
})
